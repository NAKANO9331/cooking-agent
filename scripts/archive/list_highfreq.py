"""列出高频未知食材（>=2 次），供网上搜索补数据"""
import json
from collections import Counter
from pathlib import Path

counter = Counter()
for f in Path("data/recipes").glob("recipe_*.json"):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        continue
    for u in d.get("_unknown", []):
        counter[u] += 1

# 过滤明显垃圾（调料N/辅料N/其他调料等占位符）
JUNK = ("调料", "辅料", "配料", "佐料", "材料", "其他调料", "复合调味料", "秘制", "自制", "特制")
items = [(n, c) for n, c in counter.most_common()
         if c >= 2 and not n.startswith(JUNK) and "（" not in n and "(" not in n]
print(f"待查高频食材 {len(items)} 种：")
for n, c in items:
    print(f"{c}\t{n}")
