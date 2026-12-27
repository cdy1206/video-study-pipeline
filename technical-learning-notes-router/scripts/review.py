"""检查证据引用、补充边界及插图记录。内容判断由主笔阅读原件后完成。"""
import argparse
from pathlib import Path
import re
import json
from jsonschema import Draft202012Validator

ROOT=Path(__file__).resolve().parents[1]
def read(file):
    return json.loads(file.read_text(encoding="utf-8"))


def audit(job):
    config=read(job/"workflow.json")
    errors=list(Draft202012Validator(read(ROOT/"assets/workflow.schema.json")).iter_errors(config))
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
    note=(job/config["draft"]).read_text()
    headings=re.findall(r'(?m)^#{1,6}\s+(.+?)\s*$',re.sub(r'(?ms)^```.*?^```\s*$','',note))
    if not headings or not note.lstrip().startswith("# "):
        raise ValueError("底稿首行需要文章标题")
    order=0
    for step in config['plan']:
        if step['heading'] not in headings[order:]:
            raise ValueError('检查正文标题及顺序 '+step['heading'])
        order=headings.index(step['heading'],order)
        if config["boundary"]=="source-only" and step["decision"] in ("example","verify"):
            raise ValueError("只据材料时不能新增假设或外部事实")
        for anchor in step["from"]:
            if anchor not in anchors:
                raise ValueError("未核对或无效的定位 "+anchor)
            used.add(anchor.split(".")[0])
    missing={k for k,v in sources.items() if v["status"]=="checked"}-used
    if missing:
        raise ValueError(f"仍有未对应到正文的来源 {missing}")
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


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("job",type=Path)
    try:
        report=audit(parser.parse_args().job.resolve())
        print("证据结构通过，仍须人工核读内容与图面。计划段数",len(report['plan']))
    except (ValueError,OSError) as exc:
        parser.error(str(exc))
