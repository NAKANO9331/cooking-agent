"""全库营养重算（用扩充后的 442 种营养表）"""
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, ".")
from app.nutrition import estimate

D = Path("data/recipes")
total_unknown = Counter()
n = 0
for f in sorted(D.glob("recipe_*.json")):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        continue
    items = [{"name": i["name"], "amount": i["amount"], "unit": i.get("unit", "g")}
             for i in d.get("ingredients", [])]
    items += [{"name": s["name"], "amount": s["amount"], "unit": s.get("unit", "g")}
              for s in d.get("seasonings", [])]
    est = estimate(items)
    servings = max(d.get("servings", 2), 1)
    d["calories_kcal"] = est["kcal"]
    d["nutrition_highlights"] = {
        "protein_g": round(est["protein_g"] / servings, 1),
        "carbs_g": round(est["carbs_g"] / servings, 1),
        "fat_g": round(est["fat_g"] / servings, 1),
    }
    d["_unknown"] = est["unknown"]
    for u in est["unknown"]:
        total_unknown[u] += 1
    f.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    n += 1

print(f"重算 {n} 道")
print(f"含未知食材的菜谱: {sum(1 for f in D.glob('recipe_*.json') if json.loads(f.read_text(encoding='utf-8')).get('_unknown'))}")
print(f"未知食材总数: {sum(total_unknown.values())}")
print("剩余未知 Top 15:")
for name, cnt in total_unknown.most_common(15):
    print(f"  {name}: {cnt}")
