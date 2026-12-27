"""复用视频采集器，核对字幕时间，在必要时转写并抽取候选原帧。"""
import html
import json
import re
import subprocess
import sys
from pathlib import Path

ACQUIRE=Path(__file__).resolve().parents[2]/"video-study-pipeline/scripts/acquire_video.py"
TIME=r"(?:(\d+):)?(\d+):(\d+)[.,](\d{1,3})"
STAMP=re.compile(TIME+r"\s*-->\s*"+TIME)


def seconds(parts):
    h,m,s,decimal=parts
    return int(h or 0)*3600+int(m)*60+int(s)+int(decimal)/10**len(decimal)


def subtitles(path):
    rows=[]
    for chunk in re.split(r'\n\s*\n',path.read_text(encoding="utf-8-sig",errors="replace")):
        match=STAMP.search(chunk)
        if not match:
            continue
        a,b=seconds(match.groups()[:4]),seconds(match.groups()[4:])
        content=chunk[match.end():].partition('\n')[2].strip()
        text=html.unescape(re.sub(r'<[^>]*>','',content))
        if text and a<b:
            rows.append((a,b,' '.join(text.split())))
    return rows


def gaps(rows,duration):
    if not rows:
        return ["无可用时间段"]
    issues=[]
    end=0
    # 空白可能来自停顿，记录为复听候选，不能直接推定缺词。
    for a,b,_ in rows:
        if a-end>max(4,min(30,duration*.12)):
            issues.append([round(end,2),a])
        end=max(end,b)
    if duration-end>max(2,min(15,duration*.06)):
        issues.append([end,duration])
    if end>duration+max(2,duration*.02):
        issues.append("字幕超出媒体时长")
    return issues


def duration_of(path):
    return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration",
                    "-of","default=nw=1:nk=1",str(path)],text=True))


def transcribe(path,folder,model):
    # 只用已安装的本地模型，不为材料自动选择云端转写。
    if not (Path.home()/".cache/whisper"/(model+".pt")).is_file():
        raise ValueError("本机没有指定的 Whisper 模型，可使用已配置的转写服务或提供字幕")
    folder.mkdir(exist_ok=True)
    subprocess.run(["whisper",str(path),"--model",model,"--fp16","False","--output_format","srt",
                    "--output_dir",str(folder),"--verbose","False","--threads","4"],check=True,stdout=subprocess.DEVNULL)
    return folder/(path.stem+".srt")


def collect(value,folder,info,add,opt):
    relative=lambda f:str(f.relative_to(folder.parent))
    reports=info.setdefault("reports",[])
    fatal={"certificate","rate_limited","tool_version","login_required","restricted","cookie_access"}
    def get(action):
        command=[sys.executable,str(ACQUIRE),str(value),"--action",action,"--output",str(folder)]
        if opt.browser:
            command.extend(["--browser", opt.browser])
        call=subprocess.run(command,capture_output=True,text=True)
        if not call.stdout:
            raise ValueError("无法运行视频采集器，请检查 video-study-pipeline 安装位置")
        path=Path(json.loads(call.stdout)["report"])
        reports.append(relative(path))
        data=json.loads(path.read_text())
        code=data.get("error_code")
        if call.returncode:
            info["warnings"].append(f"{action} 获取失败 {code}")
            if action=="probe" or code in fatal or call.returncode in (2,130):
                raise ValueError("视频采集暂停，请核查采集报告")
        return data,[folder/f for f in data["artifacts"]]

    media=None
    tracks=[]
    if isinstance(value,str):
        info['origin']="视频链接，见脱敏采集报告"
        meta,_=get("probe")
        info.update(origin=meta["canonical_url"],title=meta["metadata"]["title"],
                    platform=meta["platform"],uploader=meta["metadata"].get("uploader"))
        duration=meta["metadata"].get("duration_seconds") or 0
        if not opt.force_asr and not opt.track:
            _,tracks=get("subtitles")
        if not opt.no_frames:
            _,videos=get("video")
            media=next(iter(videos),None)
    else:
        media=value
        duration=duration_of(media)
        if not opt.force_asr:
            tracks=[p for suffix in (".srt",".vtt") if (p:=media.with_suffix(suffix)).is_file()]
    if opt.track and not opt.force_asr:
        tracks=[Path(opt.track).expanduser().resolve()]
    if not duration and media:
        duration=duration_of(media)
    ranked=[]
    for path in tracks:
        data=subtitles(path)
        if data:
            missing=gaps(data,duration) if duration else []
            ranked.append((bool(missing),not bool(re.search(r'zh|chinese',path.name,re.I)),len(missing),path,data,missing))
    rows=[]
    if ranked:
        _,_,_,track,rows,issues=min(ranked,key=lambda row:row[:3])
        info["subtitle"]=track.name
        info["subtitle_candidates"]=[path.name for path in tracks]
        info["subtitle_gaps"]=issues
    if opt.force_asr or not rows or issues or not duration:
        audio=media
        if not media and isinstance(value,str):
            _,files=get("audio")
            audio=next(iter(files),None)
        if not audio:
            raise ValueError("缺少完整语音或可用字幕")
        duration=duration or duration_of(audio)
        path=transcribe(audio,folder/"asr",opt.model)
        rows=subtitles(path)
        info.update(method="asr",transcript=relative(path))
    else:
        info.update(method="subtitles")
    if not rows:
        raise ValueError("无有效语音时间段，需复核音轨")
    info.update(duration=duration,check_intervals=gaps(rows,duration))
    if info["check_intervals"]:
        info['warnings'].append("时间覆盖疑点，需复听并记录处理结果")
    if len(rows)>1 and any(a[0]>b[0] for a,b in zip(rows,rows[1:])):
        info["warnings"].append("时间戳非单调，核对轨道和顺序")
    for a,b,text in rows:
        add(f"{a:.3f}–{b:.3f} s",text)
    if media:
        info["media"]=str(media) if not isinstance(value,str) else relative(media)
    if not media or opt.no_frames:
        info['warnings'].append("未提取原帧，仅按语音或字幕解释")
        return
    streams=subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-show_entries",
                                      "stream=index","-of","csv=p=0",str(media)])
    if not streams.strip():
        info["warnings"].append("仅音轨")
        return
    # 分布在整条时间轴的初筛，不替代对板书变化与关键时刻的补抽。
    count=min(len(rows),max(3,min(60,int(duration/45)+1)))
    frames=info['frame_candidates']=[]
    for k in range(count):
        idx=round(k*(len(rows)-1)/max(count-1,1))
        a,b,_=rows[idx]
        t=min((a+b)/2,max(0,duration-.15))
        file=folder/f"frame-{idx+1:05}.jpg"
        subprocess.run(["ffmpeg","-v","error","-ss",str(t),"-i",str(media),"-frames:v","1",
                        "-q:v","2",str(file)],check=True)
        if file.exists():
            frames.append({"anchor":info["anchors"][idx]["id"],"t":round(t,3),"file":relative(file)})
    if not frames:
        info['warnings'].append("没有抽到可读原帧")
