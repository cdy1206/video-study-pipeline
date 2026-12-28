"""把多种输入保存为一份可定位的证据底稿，保留源文件及页图。"""
import argparse
import csv
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
import media_input

MEDIA={".mp4",".mov",".webm",".mkv",".m4v",".avi",".flv",".mts",".m4a",".mp3",".opus",".wav",".flac",".aac",".ogg",".aiff"}
IMAGE={".png",".jpg",".jpeg",".webp",".heic",".bmp",".tif",".tiff",".gif"}
SLIDES={".ppt",".pptx",".ppsx",".odp"}
DOC={".doc",".docx",".odt",".rtf"}
TEXT={".md",".txt",".markdown",".log",".tex",".jsonl",".yaml",".yml",".json",".py",".cpp",".tsv",".csv",".js",".c",".go",".rs",".java",".xml",".rst",".sql",".sh",".ts",".jsx",".tsx"}


def save(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n")


def ocr(file,target):
    helper=Path(__file__).with_name("recognize.swift")
    if sys.platform=="darwin" and shutil.which("swift"):
        compiled=target.parent.parent/".ocr"
        command=[str(compiled)] if compiled.exists() else ["swift",str(helper)]
        process=subprocess.run(command+[str(file)],capture_output=True,text=True)
        if process.returncode==0:
            raw=json.loads(process.stdout)
            rows=sorted(raw,key=lambda r:(r['y']//12,r['x']))
            save(target,rows)
            return "\n".join(f"[y={r['y']} x={r['x']}] "+r['text'] for r in rows)
    if shutil.which("tesseract"):
        langs=subprocess.check_output(["tesseract","--list-langs"],text=True)
        if "chi_sim" in langs:
            return subprocess.check_output(["tesseract",str(file),"stdout","-l","chi_sim+eng"],text=True)
    return ""


def convert(file,folder,fmt):
    subprocess.run(["soffice","-env:UserInstallation="+(folder/"lo").as_uri(),"--headless",
                    "--convert-to",fmt,"--outdir",str(folder),str(file)],check=True,stdout=subprocess.DEVNULL,timeout=240)
    path=folder/(file.stem+"."+fmt)
    if not path.exists():
        raise ValueError("Office 转换未产出文件")
    return path


def collect_one(src,folder,info,opt,body):
    folder.mkdir()
    job=folder.parent
    relative=lambda f: str(f.relative_to(job))
    def add(label,text,view=None):
        refs=info["anchors"]
        key=f'{info["id"]}.{len(refs)+1}'
        row=dict(id=key,where=label)
        if view:
            row['view']=str(view)
        refs.append(row)
        body.append(f"### {key} · {label}\n\n"+(text.strip() or "〔待看原图，文字层为空〕")+
                    (f"\n\n原件 {view}" if view else ""))
    if isinstance(src,str) or src.suffix.lower() in MEDIA:
        info['kind']='media'
        media_input.collect(src,folder,info,add,opt)
        return
    ext=src.suffix.lower()
    info.update(kind=ext[1:] or "text",method="native")
    if ext in {".vtt",".srt"}:
        for start,end,text in media_input.subtitles(src):
            add(f"{start:.3f}–{end:.3f} s",text)
        info['warnings'].append("只有字幕，缺少媒体时长和原帧，覆盖范围以现有时间段为准")
    elif ext in IMAGE:
        from PIL import Image
        try:
            with Image.open(src) as im:
                info["size"]=list(im.size)
                if getattr(im,"n_frames",1)>1:
                    info['warnings'].append("多帧图片，须逐帧补查")
        except OSError:
            pass
        info.update(method="visual" if opt.no_ocr else "ocr+visual")
        text="" if opt.no_ocr else ocr(src,folder/"boxes.json")
        info["warnings"].append("须对照原图复核分栏、箭头、公式及低置信文字")
        add("原图 · 坐标从左上起算",text,src)
    elif ext==".pdf" or ext in SLIDES|DOC:
        import fitz
        slides=ext in SLIDES
        notes={}
        if slides:
            try:
                from pptx import Presentation
                deck=Presentation(str(src if ext in (".pptx",".ppsx") else convert(src,folder,"pptx")))
                for idx,slide in enumerate(deck.slides,1):
                    if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                        notes[idx]=slide.notes_slide.notes_text_frame.text.strip()
                info["slides"]=len(deck.slides)
            except Exception:
                info['warnings'].append("无法完整读取备注，请检查原始幻灯片")
        if ext!=".pdf":
            info["method"]="office+pdf"
            src=convert(src,folder,"pdf")
        with fitz.open(src) as doc:
            if doc.needs_pass:
                raise ValueError("PDF 需要解锁")
            info['pages']=len(doc)
            if slides and info.get("slides")!=len(doc):
                save(folder/"notes.json",notes)
                notes={}
                info["warnings"].append("放映页数与原稿不同，备注单存，需核对隐藏页")
            if opt.pages and opt.pages[1]>len(doc):
                raise ValueError("指定范围超出文件页数")
            for page in doc:
                n=page.number+1
                if opt.pages and not opt.pages[0]<=n<=opt.pages[1]:
                    continue
                text=page.get_text(sort=True).strip()
                label=("幻灯片 " if slides else "物理页 ")+str(n)
                file=folder/f"page-{n:04}.png"
                scale=min(2.4,2048/max(page.rect.width,page.rect.height))
                page.get_pixmap(matrix=fitz.Matrix(scale,scale),alpha=False).save(file)
                if len(text)<18 or text.count("�")>len(text)/20:
                    info['warnings'].append(f"{label} 文字层稀少或异常，核对页图")
                    if not opt.no_ocr:
                        text+="\n〔识别候选〕\n"+ocr(file,folder/f"{n}-ocr.json")
                if notes.get(n):
                    text+="\n\n〔演讲者备注〕\n"+notes[n]
                add(label,text,relative(file))
    elif ext in {".html",".htm"}:
        from bs4 import BeautifulSoup
        soup=BeautifulSoup(src.read_bytes(),"html.parser")
        main=soup.find('article') or soup.find('main') or soup
        for unused in main.select('script,style,nav,footer,form,aside'):
            unused.decompose()
        info["method"]="html+pandoc"
        links=[node.get('src','') for node in main.select('img')]
        save(folder/"image-sources.json",links)
        if links:
            info['warnings'].append("核对原文图片及图注，见 image-sources.json")
        text=subprocess.check_output(["pandoc","-f","html","-t","gfm","--wrap=none"],input=str(main),text=True)
        for part in re.split(r"(?m)(?=^#{1,4} )",text):
            if part.strip():
                add("正文段 "+str(len(info["anchors"])+1),part)
    elif ext==".ipynb":
        for i,cell in enumerate(json.loads(src.read_text())["cells"],1):
            add(f"单元 {i} · {cell['cell_type']}","".join(cell["source"]))
            if cell.get('outputs'):
                info['warnings'].append(f"单元 {i} 有既存输出，需对照原件，不执行")
    elif ext in {".xlsx",".xlsm"}:
        from openpyxl import load_workbook
        from io import StringIO
        book=load_workbook(src,read_only=True,data_only=False)
        for sheet in book:
            output=StringIO()
            csv.writer(output,delimiter="\t").writerows(sheet.values)
            add(f"工作表 {sheet.title}",output.getvalue())
        info["warnings"].append("保留公式原文，核实合并单元格、图和缓存值")
        book.close()
    elif ext in TEXT or not ext:
        text=src.read_text(encoding=opt.encoding)
        lines=text.splitlines()
        for start in range(0,len(lines),80):
            add(f"行 {start+1}–{min(len(lines),start+80)}","\n".join(lines[start:start+80]))
    else:
        raise ValueError("该格式需先转换或导出可读原件")
    if not info["anchors"]:
        raise ValueError("未找到有效内容")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("job",type=Path)
    p.add_argument("inputs",nargs="+")
    p.add_argument("--pages",nargs=2,type=int,metavar=("FIRST","LAST"))
    p.add_argument("--no-ocr",action="store_true")
    p.add_argument("--no-frames",action="store_true")
    p.add_argument("--force-asr",action="store_true")
    p.add_argument("--model",default="base")
    p.add_argument("--browser",help="只在已有授权时传给旧采集器")
    p.add_argument("--track",help="单个视频的外部字幕")
    p.add_argument("--encoding",default="utf-8-sig")
    p.add_argument("--boundary",choices=("needed","source-only","extended"),default="needed")
    p.add_argument("--outputs",nargs="+",choices=("html","pdf","markdown","feishu","slides","replay"),default=["html","pdf"])
    o=p.parse_args()
    inputs=[]
    for v in o.inputs:
        if v.startswith(("https://","http://")) or re.fullmatch(r'BV\w{10}',v):
            inputs.append(v)
        else:
            path=Path(v).expanduser().resolve()
            if path.is_dir():
                inputs.extend(sorted((i for i in path.rglob("*") if i.is_file() and not any(x.startswith('.') for x in i.relative_to(path).parts)),key=lambda f:re.sub(r'\d+',lambda m:m[0].zfill(15),str(f))))
            else:
                inputs.append(path)
    if not inputs or (o.track and len(inputs)!=1):
        p.error("请提供材料，单独指定字幕只适用于一条视频")
    if o.pages and not 1<=o.pages[0]<=o.pages[1]:
        p.error("页码从 1 开始")
    job=o.job.expanduser().resolve()
    job.mkdir(parents=True,exist_ok=False)
    if any(isinstance(s,Path) and s.suffix.lower() in IMAGE for s in inputs) and len(inputs)>3 and sys.platform=="darwin" and not o.no_ocr and shutil.which("swiftc"):
        subprocess.run(["swiftc",str(Path(__file__).with_name("recognize.swift")),"-o",str(job/".ocr")],capture_output=True)
    raw=[]; body=[]
    for i,src in enumerate(inputs,1):
        label=f"S{i:02d}"
        info=dict(id=label,origin=str(src),kind="unknown",warnings=[],anchors=[],status="pending")
        raw.append(info)
        body.append(f"## {label} · "+("视频" if isinstance(src,str) else src.name))
        try:
            if isinstance(src,Path) and not src.exists():
                raise ValueError('原文件不存在，请核对是否改名或移动')
            collect_one(src,job/label,info,o,body)
            if o.pages and info.get("pages"):
                info['page_range']=o.pages
            info['status']='review'
        except Exception as error:
            info['status']='blocked'
            info['warnings'].append(str(error) if isinstance(error,ValueError) else type(error).__name__+" 请核对文件或本机依赖")
        save(job/"source_manifest.json",raw)
        (job/"unified_source.md").write_text("\n\n".join(body)+"\n")
        print(label,info['kind'],len(info["anchors"]),info["status"],flush=True)
    save(job/"asset_manifest.json",{"asset_schema_version":"1","items":[]})
    save(job/"workflow.json",dict(version=1,outputs=o.outputs,boundary=o.boundary,reader="",question="",
         writing="article" if set(o.outputs)&{"html","pdf","markdown","feishu"} else "other",
         sources={r['id']:dict(status=r["status"],note="") for r in raw},
         plan=[],readback="",draft="deep_note.md",deliveries={}))
    (job/".ocr").unlink(missing_ok=True)
    return int(any(s["status"]=="blocked" for s in raw))*3


if __name__=="__main__":
    sys.exit(main())
