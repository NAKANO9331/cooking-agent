"""查热量异常残留"""
import json
from pathlib import Path

rows = []
for f in sorted(Path("data/recipes").glob("recipe_*.json")):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        rows.append(d)
    except Exception:
        pass
rows.sort(key=lambda r: -r.get("calories_kcal", 0))
for d in rows[:5]:
    print(f"【{d['title']}】{d['calories_kcal']}kcal")
    for i in d.get("ingredients", []):
        print(f"  {i['name']} {i['amount']}{i['unit']}")
    for s in d.get("seasonings", []):
        print(f"  调料 {s['name']} {s['amount']}{s['unit']}")
    print()
