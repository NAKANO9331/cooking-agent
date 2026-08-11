"""定位 3688 正文菜谱起点"""
import pathlib
import re

t = pathlib.Path("data/source_extracted/3688道家常菜谱.txt").read_text(encoding="utf-8")
pages = re.split(r"<!-- 第(\d+)页 -->", t)

found = 0
for i in range(1, len(pages), 2):
    content = pages[i]
    if "主料" in content and len(content) > 200:
        found += 1
        if found <= 3:
            print(f"第{pages[i-1]}页: {content[:180]}")
            print()
print("含主料页数:", found)
