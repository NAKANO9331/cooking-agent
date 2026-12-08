"""查剩余异常热量菜谱的食材明细"""
import json
from pathlib import Path

rows = []
for f in sorted(Path("data/recipes").glob("recipe_*.json")):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        rows.append(d)
    except Exception:
        pass
bad = [d for d in rows if d.get("calories_kcal", 0) > 5000]
for d in bad[:4]:
    print(f"【{d['title']}】{d['calories_kcal']}kcal")
    for i in d.get("ingredients", [])[:8]:
        print(f"  {i['name']} {i['amount']}{i['unit']}")
    print()
