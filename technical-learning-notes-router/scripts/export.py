"""按复核过的同一份底稿生成本地交付件。飞书只生成待导入目录，不调用远端写操作。"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import unquote,urlsplit
from review import audit,ROOT,read

def run(args,folder,source=None):
    return subprocess.run(args,cwd=folder,input=source,text=True,check=True,stdout=subprocess.PIPE).stdout

def walk(node):
    if isinstance(node,list):
        for item in node:
            yield from walk(item)
    elif isinstance(node,dict):
        if 't' in node:
            yield node
        for child in node.values():
            yield from walk(child)


def prepare(job,note):
    article=json.loads(run(['pandoc','--fail-if-warnings','-f','markdown-implicit_figures-smart-raw_html-raw_tex','-t','json'],job,note))
    # 不把文稿前置元数据传给导出模板。
    article['meta']={}
    paths={}
    for node in walk(article):
        if node['t'] not in ('Image','Link'):
            continue
        url=node['c'][-1][0]
        target=urlsplit(url)
        if target.scheme or target.netloc:
            if node['t']=='Image' or target.scheme not in ("http","https","mailto"):
                raise ValueError("请先将图片落在本地，并核对外部链接")
            continue
        if not target.path:
            continue
        path=(job/unquote(target.path)).resolve()
        if not path.is_relative_to(job) or not path.is_file() or Path(unquote(target.path)).is_absolute():
            raise ValueError("链接须指向工作目录内的实际文件 "+url)
        paths[url]=path
    return article,paths


def feishu(job,out,article,paths):
    import copy
    article=copy.deepcopy(article)
    folder=out/"feishu"
    folder.mkdir()
    (folder/"images").mkdir()
    local=[]
    number=0
    # 统一处理语法树中的图片，避免误改围栏代码里的示例链接。
    for item in list(walk(article)):
        if item["t"] not in ("Image","Link"):
            continue
        url=item["c"][-1][0]
        if url not in paths:
            continue
        path=paths[url]
        if item["t"]=="Link":
            local.append(url)
            item["t"]="Span"
            item["c"]=item["c"][:2]
            continue
        number+=1
        ext=path.suffix.lower()
        target=folder/"images"/(f"fig-{number:03}"+(".png" if ext==".svg" else ext))
        if ext==".svg":
            subprocess.run(["rsvg-convert","--keep-aspect-ratio","--width","1800",str(path),"-o",str(target)],check=True)
        elif ext in (".png",".jpg",".jpeg",".webp",".gif"):
            shutil.copyfile(path,target)
        else:
            raise ValueError("请先把插图转成飞书可用的图片格式")
        if target.stat().st_size>20*1024**2:
            raise ValueError("飞书图片过大，需先处理 "+target.name)
        item["c"][-1][0]="@./images/"+target.name
    text=run(["pandoc","-f","json","-t","gfm-tex_math_gfm+tex_math_dollars","--wrap=none"],job,json.dumps(article))
    if text.count("](@./images/")<number:
        raise ValueError("飞书图片锚点不完整")
    (folder/"article.md").write_text(text)
    if local:
        (folder/"附件待处理.json").write_text(json.dumps(local,ensure_ascii=False,indent=2))
        print("飞书预备稿有本地链接，已保留标题。按清单处理附件后再发。")
    return {"file":"feishu/article.md","status":"prepared","images":number,"attachments_pending":len(local)}


def article_page(job,article,title):
    args=["pandoc","-f","json","-t","html5","--standalone","--embed-resources","--toc","--toc-depth=6",
          "--template="+str(ROOT/"assets/reading-page.html"),"--metadata","pagetitle="+title,
          "--math-method=mathml","--wrap=none","--syntax-highlighting=none","--fail-if-warnings"]
    raw=run(args,job,json.dumps(article))
    return raw.replace("</style>",(ROOT/"assets/book.css").read_text()+"\n</style>",1)


def check_page(file,pdf,expected):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch()
        page=browser.new_page()
        issues=[]
        page.on("pageerror",lambda e:issues.append(str(e)))
        page.route(re.compile('^https?://'),lambda route:route.abort())
        page.goto(file.as_uri())
        for width in [390,1440]:
            page.set_viewport_size({"width":width,"height":900})
            page.evaluate("document.fonts.ready")
            problems=page.evaluate("""() => {
            const all=q=>[...document.querySelectorAll(q)];
            return [all('main img').length, all('main img').filter(i=>!i.naturalWidth).length,
            all('a[href^="#"]').filter(a=>a.hash&&!document.getElementById(decodeURIComponent(a.hash.slice(1)))).length,
            document.documentElement.scrollWidth-innerWidth,all('main > p').filter(e=>/^\\s*\\|.*\\|\\s*$/m.test(e.innerText)&&!e.querySelector('math')).length]
            }""")
            if problems!=[expected,0,0,0,0]:
                issues.append((width,problems))
        if issues:
            raise ValueError(f"图片、锚点、宽度或表格异常 {issues}")
        if pdf:
            page.emulate_media(media='print')
            page.set_viewport_size({"width":650,"height":960})
            page.evaluate("""() => {
              for(const d of document.querySelectorAll('main details'))d.open=true;
              for(const m of document.querySelectorAll('math[display=block]')){
                const p=m.parentElement;
                if (p.scrollWidth>p.clientWidth) m.style.fontSize=Math.max(.68,p.clientWidth/p.scrollWidth*.97)+'em';
              }
            }""")
            page.pdf(path=str(pdf),format="A4",display_header_footer=True,header_template="<div></div>",
                     footer_template='<div style="font-size:9px;margin:auto;color:#48617b"><span class="pageNumber"></span> / <span class="totalPages"></span></div>',
                     print_background=True,margin={"top":"18mm","bottom":"19mm","left":"18mm","right":"18mm"})
            import fitz
            with fitz.open(pdf) as doc:
                if not len(doc) or not doc[0].get_text().strip():
                    raise ValueError("PDF 为空")
                print("PDF 页数",len(doc))
        browser.close()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("job",type=Path)
    p.add_argument("--name",default="学习文稿")
    p.add_argument("--dir",default="delivery")
    opt=p.parse_args()
    if not all(re.fullmatch(r"[^/\\\x00]+",name) and name not in (".","..") for name in (opt.name,opt.dir)):
        p.error("名称中请勿含路径")
    job=opt.job.resolve()
    cfg=audit(job)
    outputs=cfg['outputs']
    dest=job/opt.dir
    if dest.exists():
        p.error("请换用新输出目录，保留原版")
    note=(job/cfg['draft']).read_text()
    article,paths=prepare(job,note)
    title=note.lstrip().splitlines()[0][2:].strip()
    records={}
    with tempfile.TemporaryDirectory(dir=job) as tmp:
        out=Path(tmp)
        if 'html' in outputs or 'pdf' in outputs:
            path=out/(opt.name+'.html')
            raw=article_page(job,article,title)
            path.write_text(raw)
            check_page(path,out/(opt.name+".pdf") if 'pdf' in outputs else None,
                       sum(n['t']=="Image" for n in walk(article)))
            if "html" not in outputs:
                path.unlink()
        if 'markdown' in outputs:
            (out/(opt.name+'.md')).write_text(note)
        if "html" in outputs or "markdown" in outputs:
            for item in walk(article):
                if item["t"]!='Link' and not (item["t"]=='Image' and 'markdown' in outputs):
                    continue
                src=paths.get(item["c"][-1][0])
                if src:
                    target=out/src.relative_to(job)
                    target.parent.mkdir(parents=True,exist_ok=True)
                    if target.exists() and target.read_bytes()!=src.read_bytes():
                        raise ValueError("输出名与附件冲突")
                    shutil.copyfile(src,target)
        for fmt,suffix in (("html",".html"),("pdf",".pdf"),("markdown",".md")):
            if fmt in outputs:
                records[fmt]={"file":opt.name+suffix,"status":"rendered"}
        if 'feishu' in outputs:
            records['feishu']=feishu(job,out,article,paths)
        for fmt in ("slides","replay"):
            if fmt in outputs:
                records[fmt]={"status":"external-renderer-required"}
                print("请继续调用专用渲染器",fmt)
        out.rename(dest)
    cfg["deliveries"][opt.dir]={"draft_sha256":hashlib.sha256(note.encode()).hexdigest(),"formats":records}
    (job/"workflow.json").write_text(json.dumps(cfg,ensure_ascii=False,indent=2)+"\n")
    print(dest)


if __name__=="__main__":
    main()
