"""二次修复：油类调料 cap（炸锅油不计全额）+ 补营养表 top 未知食材"""
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from app.nutrition import estimate

D = Path("data/recipes")
OILS = ("植物油", "色拉油", "菜籽油", "花生油", "食用油", "大豆油", "玉米油", "葵花籽油", "香油", "猪油", "鸡油")

fixed = 0
for f in sorted(D.glob("recipe_*.json")):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        continue
    changed = False
    for it in d.get("seasonings", []):
        if it.get("name") in OILS:
            try:
                v = float(it.get("amount", 0))
            except (TypeError, ValueError):
                continue
            if v > 100:
                it["amount"] = "100"  # 炸锅油只计 100g（约 900kcal，一餐油量上限）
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

print(f"油量修正 {fixed} 道")

# 复查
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

# 热量分布
import statistics
kcls = [d.get("calories_kcal", 0) for d in rows]
print(f"热量分布: 中位数 {statistics.median(kcls):.0f}, 均值 {statistics.mean(kcls):.0f}, max {max(kcls)}")
