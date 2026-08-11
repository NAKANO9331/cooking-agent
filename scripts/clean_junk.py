"""清理 LLM 垃圾调料占位符 + 最终重算"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, ".")
from app.nutrition import estimate

D = Path("data/recipes")
JUNK = re.compile(r"^(调料|调味料|辅料|配料|佐料|材料)(（|\(|$)|(具体未明|种类未明|未明|适量适量|适量少许)$|^[（(].*[）)]$")

cleaned = 0
for f in sorted(D.glob("recipe_*.json")):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        continue
    before = len(d.get("seasonings", []))
    d["seasonings"] = [s for s in d.get("seasonings", [])
                       if not JUNK.search(str(s.get("name", "")))]
    if len(d.get("seasonings", [])) != before:
        cleaned += 1
        # 重算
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

print(f"清理垃圾调料: {cleaned} 道")

# 统计
total_unknown = 0
unknown_recipes = 0
for f in sorted(D.glob("recipe_*.json")):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        continue
    if d.get("_unknown"):
        unknown_recipes += 1
        total_unknown += len(d["_unknown"])
n = len(list(D.glob("recipe_*.json")))
print(f"库: {n} 道 | 含未知食材: {unknown_recipes} 道 | 未知食材总数: {total_unknown}")
