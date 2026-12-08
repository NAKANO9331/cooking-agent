"""三次修复：油类调料用 endswith 匹配 + 查 max 异常"""
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from app.nutrition import estimate

D = Path("data/recipes")

# 查 max 异常
rows = []
for f in sorted(D.glob("recipe_*.json")):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        rows.append(d)
    except Exception:
        pass
rows.sort(key=lambda r: -r.get("calories_kcal", 0))
print("max 3:")
for d in rows[:3]:
    print(f"  {d['title']}: {d['calories_kcal']}kcal")
    for s in d.get("seasonings", []):
        if "油" in s.get("name", ""):
            print(f"    油调料: {s['name']} {s['amount']}{s['unit']}")
    for i in d.get("ingredients", [])[:5]:
        print(f"    {i['name']} {i['amount']}{i['unit']}")

# 修复：name endswith 油 且 amount > 100
fixed = 0
for f in sorted(D.glob("recipe_*.json")):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        continue
    changed = False
    for it in d.get("seasonings", []):
        nm = it.get("name", "")
        if nm.endswith("油") and "椒盐" not in nm:
            try:
                v = float(it.get("amount", 0))
            except (TypeError, ValueError):
                continue
            if v > 100:
                it["amount"] = "100"
                changed = True
    if changed:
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
        f.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        fixed += 1
print(f"\nendswith 油 修正 {fixed} 道")

rows = []
for f in sorted(D.glob("recipe_*.json")):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        rows.append(d)
    except Exception:
        pass
bad = [d for d in rows if d.get("calories_kcal", 0) > 5000]
print(f"仍 >5000kcal: {len(bad)}")
for d in bad[:5]:
    print(f"  {d['title']}: {d['calories_kcal']}kcal")
