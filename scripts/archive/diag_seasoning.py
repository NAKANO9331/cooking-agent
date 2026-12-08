"""看椒盐小土豆的调料明细"""
import json
from pathlib import Path

for title in ["椒盐小土豆", "锅包肉"]:
    for f in Path("data/recipes").glob("recipe_*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if d.get("title") == title:
            print(f"【{title}】{d['calories_kcal']}kcal")
            for s in d.get("seasonings", []):
                print(f"  调料 {s['name']} {s['amount']}{s['unit']}")
            print()
            break
