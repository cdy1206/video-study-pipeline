"""读取公开的布局分类，从用户指定的本地目录中找出候选原图。"""
import argparse
import json
from pathlib import Path

p = argparse.ArgumentParser(description=__doc__)
taxonomy = json.loads((Path(__file__).resolve().parents[1]/"assets/layouts.json").read_text(encoding="utf-8"))
p.add_argument("leaf", nargs="?", choices=taxonomy["leaves"])
p.add_argument("--library", type=Path)
options = p.parse_args()
for code,record in taxonomy["leaves"].items():
    if options.leaf and code != options.leaf:
        continue
    print(code,taxonomy["families"][code[0]],record["name"],record["question"])
    if options.leaf:
        print(record["layout"], "相邻组", *record["adjacent"])
        if options.library:
            for path in sorted((options.library/code).glob("*")):
                if path.is_file() and path.suffix.lower() in {".png",".jpg",".jpeg",".webp",".svg"}:
                    print(path.resolve())
