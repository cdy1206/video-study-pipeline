"""检查证据引用、补充边界及插图记录。内容判断由主笔阅读原件后完成。"""
import argparse
from pathlib import Path
import re
import json
from jsonschema import Draft202012Validator

ROOT=Path(__file__).resolve().parents[1]
def read(file):
    return json.loads(file.read_text(encoding="utf-8"))


def audit(job, outline=False):
    config=read(job/"workflow.json")
    article=config.get("writing")=="article"
    schema=read(ROOT/"assets/workflow.schema.json")
    if outline:
        # 通读记录在正文完成后填写。
        schema["required"].remove("readback")
        schema["properties"].pop("readback")
    errors=list(Draft202012Validator(schema).iter_errors(config))
    if errors:
        raise ValueError("\n".join(e.json_path+": "+e.message[:160] for e in errors[:12]))
    raw=read(job/"source_manifest.json")
    sources=config["sources"]
    if {item['id'] for item in raw}!=set(sources):
        raise ValueError("来源清单不一致")
    used=set()
    anchors=set()
    for item in raw:
        key=item["id"]
        if sources[key]["status"]=="checked":
            if item["status"]=="blocked" or not item["anchors"]:
                raise ValueError(key+" 缺少可用证据，请补采或明确排除")
            anchors.update(a["id"] for a in item["anchors"])
    for step in config['plan']:
        if config["boundary"]=="source-only" and step["decision"] in ("example","verify"):
            raise ValueError("只据材料时不能新增假设或外部事实")
        for anchor in step["from"]:
            if anchor not in anchors:
                raise ValueError("未核对或无效的定位 "+anchor)
            used.add(anchor.split(".")[0])
    missing={k for k,v in sources.items() if v["status"]=="checked"}-used
    if missing:
        raise ValueError(f"仍有未对应到正文的来源 {missing}")
    draft=job/config["draft"]
    plan=config["plan"]
    prior=job/"outline.json"
    if outline:
        if article:
            if not prior.exists() and draft.exists() and draft.read_text().strip():
                raise ValueError("请在写新讲义之前核对提纲。已有稿件先保留原版，另开修订稿。")
            if not any(step["visuals"] for step in plan):
                raise ValueError("完整讲义需要规划对比表，在 visuals 记录可辨认的表头")
            for step in plan:
                if step["result"].strip() in (step["heading"].strip(),step["join"].strip()):
                    raise ValueError("请说明本节新增的结论 "+step["heading"])
            # 保留首次提纲，允许随事实核对调整现版。
            first=read(prior)["initial"] if prior.exists() else plan
            prior.write_text(json.dumps({"initial":first,"current":plan},ensure_ascii=False,indent=2)+"\n")
        return config
    if article and (not prior.is_file() or read(prior)["current"]!=plan):
        raise ValueError("尚未核对当前讲义提纲，请先运行 review.py 工作目录 --outline")
    note=draft.read_text()
    headings=re.findall(r'(?m)^#{1,6}[ \t]+(.+?)[ \t]*$',re.sub(r'(?ms)^```.*?^```\s*$','',note))
    if not headings or not note.lstrip().startswith("# "):
        raise ValueError("底稿首行需要文章标题")
    if article:
        check_article(note,plan)
    else:
        order=0
        for step in plan:
            if step['heading'] not in headings[order:]:
                raise ValueError('检查正文标题及顺序 '+step['heading'])
            order=headings.index(step['heading'],order)
    index=ROOT/"assets/visual-library/index.json"
    visual=read(index) if index.exists() else {}
    for row in read(job/"asset_manifest.json").get("items",[]):
        if not row.get("reason"):
            raise ValueError("缺少选图或舍弃理由")
        if row.get("insert"):
            path=row.get("path","")
            if not path or path not in note or not (job/path).is_file():
                raise ValueError("正文插图没有落位 "+path)
            if row.get("kind")=="new":
                refs=row.get("seen",[])
                if visual and any(k not in visual for k in refs):
                    raise ValueError("无效参考图号")
                if not (refs or row.get("exception")) or not all(row.get(k) for k in ("borrow","avoid","prompt")):
                    raise ValueError("新增图须记录看过的参考或例外，以及借鉴、舍弃和绘图说明")
    return config


def check_article(note, plan):
    """用渲染后的结构核对声明的图表，不以关键词代替内容判断。"""
    import subprocess
    from bs4 import BeautifulSoup
    doc=BeautifulSoup(subprocess.run(
        ["pandoc","-f","markdown-implicit_figures-smart-raw_html-raw_tex","-t","html5","--mathml"],
        input=note,check=True,capture_output=True,text=True).stdout,"html.parser")
    def clean(s):
        return re.sub(r"\s+", "", s)
    titles=[clean(h.get_text()) for h in doc.select("h1,h2,h3,h4,h5,h6")]
    planned=[clean(s["heading"]) for s in plan]
    order=0
    for title in planned:
        if title not in titles[order:]:
            raise ValueError("检查正文标题及顺序 "+title)
        order=titles.index(title,order)
    if not doc.h2 or not doc.table:
        raise ValueError("完整讲义需要小标题和对比表")
    for head in doc.select("h2,h3,h4,h5,h6"):
        title=clean(head.get_text())
        following=head.find_next_sibling()
        if following is None or following.name in ("h2","h3","h4","h5","h6"):
            raise ValueError("请补出层级关系，或合并连续标题 "+title)
        if re.fullmatch(r"(?:\d+[.、]?)?(?:资料范围|资料与核对说明|原始资料|资料说明与复现实验|原件索引)",title):
            raise ValueError("原始资料定位应移到内部工作记录 "+title)
        if head.name in ("h2","h3") and title not in planned and not re.fullmatch(
                r"(?:\d+[.、]?)?(?:本章|本周|全书|全文)?(?:小结|总结)",title):
            raise ValueError("提纲未覆盖正文小节 "+title)
    ending=doc.select("h2")[-1]
    markers=[ending]+ending.find_all_next(["h3","h4","h5","h6","strong"])
    summary=re.compile(r"^(?:第?[0-9一二三四五六七八九十.、章节]+)?(?:本章|本周|全文|全书|本节|内容)?(?:小结|总结|结语|结论)")
    if not any(summary.match(clean(n.get_text())) for n in markers):
        raise ValueError("请用标题或加粗的总结段回应开篇问题")
    labels=[clean(cell.get_text()) for cell in doc.select("table th,table td,caption")]
    labels.extend(clean(im.get(key,"")) for im in doc.select("img") for key in ("alt","src"))
    for node in doc.select("pre,code"):
        node.extract()
    if re.search(r"原图取自第|课件(?:还列出|中的例子)|原始截图见",doc.get_text()):
        raise ValueError("请移除原件回查话术，留下判断所需的事实")
    for step in plan:
        for ref in step["visuals"]:
            if not any(clean(ref) in label for label in labels):
                raise ValueError(f"{step['heading']} 的图表未找到 {ref}")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job",type=Path)
    parser.add_argument("--outline",action="store_true",help="在撰稿前检查提纲与证据，不读取成稿内容")
    args=parser.parse_args()
    try:
        report=audit(args.job.resolve(),outline=args.outline)
        if args.outline:
            for item in report["plan"]:
                print(item["heading"],"｜",item["join"],"→",item.get("result",item["reason"]))
        else:
            print("证据结构通过，仍须人工核读内容与图面。计划段数",len(report['plan']))
    except (ValueError,OSError) as exc:
        parser.error(str(exc))
