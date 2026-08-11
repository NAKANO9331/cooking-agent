"""列出全部剩余未知食材（去重+出现次数）"""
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

print(f"去重后 {len(counter)} 种未知食材，总出现 {sum(counter.values())} 次")
print("\n=== 全部清单（按次数降序）===")
for name, cnt in counter.most_common():
    print(f"{cnt}\t{name}")
