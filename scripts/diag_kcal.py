"""查热量异常根因 + 未知食材 top 榜"""
import json
from collections import Counter
from pathlib import Path

files = sorted(Path("data/recipes").glob("recipe_*.json"))

print("=== 热量异常 Top 5 ===")
rows = []
for f in files:
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        rows.append(d)
    except Exception:
        pass
rows.sort(key=lambda r: -r.get("calories_kcal", 0))
for d in rows[:3]:
    print(f"\n【{d['title']}】{d['calories_kcal']}kcal")
    for i in d.get("ingredients", []):
        print(f"  {i['name']} {i['amount']}{i['unit']}")
    for s in d.get("seasonings", []):
        print(f"  调料 {s['name']} {s['amount']}{s['unit']}")

print("\n=== 未知食材 Top 20 ===")
unk_counter = Counter()
for d in rows:
    for u in d.get("_unknown", []):
        unk_counter[u] += 1
for name, n in unk_counter.most_common(20):
    print(f"  {name}: {n}")
