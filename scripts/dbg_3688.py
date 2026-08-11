"""调试 parse_3688：看页面结构和解析失败原因"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scripts.parse_3688 import extract_recipe

SRC = ROOT / "data" / "source_extracted" / "3688道家常菜谱.txt"
text = SRC.read_text(encoding="utf-8")
pages = re.split(r"<!-- 第\d+页 -->", text)
pages = [p for p in pages if len(p.strip()) > 30]

print(f"总页块: {len(pages)}")

# 看第 100 页的原始行（含 repr 看制表符）
p100 = pages[99]
lines = [l for l in p100.split("\n") if l.strip()]
print("\n=== 第100页 前 25 行（repr 显示制表符）===")
for l in lines[:25]:
    print(repr(l))

# 测试 extract_recipe
print("\n=== extract_recipe 测试 ===")
rec = extract_recipe(p100, 0)
print(json.dumps(rec, ensure_ascii=False, indent=1)[:800] if rec else "None")

# 检查几页的标题提取
ok = 0
for i, page in enumerate(pages):
    r = extract_recipe(page, 0)
    if r:
        ok += 1
print(f"\n可解析页: {ok}/{len(pages)}")
