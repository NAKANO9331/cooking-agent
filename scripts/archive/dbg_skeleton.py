"""调试骨架提取"""
import re
import sys
from pathlib import Path

sys.path.insert(0, ".")
from scripts.prep_skeleton import extract_skeleton

t = Path("data/source_extracted/ocr_DM经典川菜100款.txt").read_text(encoding="utf-8")
print("文件开头 100 字符:", repr(t[:100]))
pages = re.split(r"(<!-- 第\d+页 -->)", t)
print(f"split 后 {len(pages)} 段")
print("前 4 段:", [p[:40] for p in pages[:4]])
# 找含泡椒鸡杂的页
for i in range(0, len(pages) - 1, 2):
    marker = pages[i]
    body = pages[i + 1]
    if marker.startswith("<!--") and "泡椒鸡杂" in body:
        print(f"\n=== {marker} 原文 {len(body)} 字符 ===")
        print("原文前 300:", body.strip()[:300].replace("\n", "|"))
        skel = extract_skeleton(body)
        print(f"\n=== 骨架 {len(skel)} 字符 ===")
        print(skel[:600])
        break
