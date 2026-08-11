"""修复热量异常：极端 amount 修正（OCR 数字粘连）+ 重算 kcal

规则：
- amount >= 10000 → /100（10000g 腊肉 → 100g）
- 5000 <= amount < 10000 → /10（5000g 油 → 500g）
- 2000 <= amount < 5000 → /2（4000g → 2000g？——保守，肉汤类 2000g 仍高，但避免误伤整鸡/整鸭等大件）
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from app.nutrition import estimate

D = Path("data/recipes")


def fix_amount(amount, unit, name):
    """返回修正后的 amount"""
    try:
        v = float(amount)
    except (TypeError, ValueError):
        return amount
    if v >= 10000:
        return v / 100
    if v >= 5000:
        return v / 10
    if v >= 2000:
        return v / 2
    return v


fixed_recipes = 0
fixed_items = 0
for f in sorted(D.glob("recipe_*.json")):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        continue
    changed = False
    for grp in ("ingredients", "seasonings"):
        for it in d.get(grp, []):
            new_v = fix_amount(it.get("amount", ""), it.get("unit", ""), it.get("name", ""))
            if str(new_v) != str(it.get("amount", "")):
                it["amount"] = str(new_v) if isinstance(new_v, float) else new_v
                changed = True
                fixed_items += 1
    if changed:
        # 重算热量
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
        fixed_recipes += 1

print(f"修正 {fixed_recipes} 道菜谱, {fixed_items} 个食材量")

# 复查异常
rows = []
for f in sorted(D.glob("recipe_*.json")):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        rows.append(d)
    except Exception:
        pass
bad = [d for d in rows if d.get("calories_kcal", 0) > 5000]
print(f"仍 >5000kcal 的: {len(bad)} 道")
for d in bad[:5]:
    print(f"  {d['title']}: {d['calories_kcal']}kcal")
