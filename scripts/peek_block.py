"""分析川菜 OCR 块结构：菜名/原料/制作的位置关系"""
import re
from pathlib import Path

t = Path("data/source_extracted/ocr_DM经典川菜100款.txt").read_text(encoding="utf-8")
blocks = re.split(r"<!-- 第\d+页 -->", t)
# 找一个含"原料"的块，完整打印
for i, b in enumerate(blocks):
    if "原料" in b and "泡椒鸡杂" in b:
        print(f"=== 块 {i} 完整内容（{len(b)} 字符）===")
        print(b.strip())
        break
