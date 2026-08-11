"""查看剩余坏别名 + 垃圾占位符清理 + 最终重算"""
import ast
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from app.nutrition import estimate, lookup

data = json.loads(open("data/nutrition/food_nutrition.json", encoding="utf-8").read())
t = open("app/nutrition.py", encoding="utf-8").read()
tree = ast.parse(t)
aliases = {}
for node in ast.walk(tree):
    if isinstance(node, ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == "ALIASES" and isinstance(node.value, ast.Dict):
                for k, v in zip(node.value.keys, node.value.values):
                    if isinstance(k, ast.Constant) and isinstance(v, ast.Constant):
                        aliases[k.value] = v.value

print("剩余坏别名:")
for k, v in aliases.items():
    if v not in data and k not in data:
        print(f"  {k} → {v}")

print(f"\n干红辣椒段: {lookup('干红辣椒段')}")
print(f"干辣椒段: {lookup('干辣椒段')}")
print(f"干红辣椒: {lookup('干红辣椒')}")

# 垃圾占位符清理（调料N/辅料N/其他调料/特制面酱等）
JUNK_RE = re_ = __import__("re").compile(
    r"^(调料|调味料|辅料|配料|佐料|材料|其他)([1-9A-G]?|（.*）?)$|^特制面酱$|^其他调料$")
removed = 0
for f in sorted(Path("data/recipes").glob("recipe_*.json")):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        continue
    before = len(d.get("seasonings", []))
    d["seasonings"] = [s for s in d.get("seasonings", []) if not JUNK_RE.search(str(s.get("name", "")))]
    if len(d.get("seasonings", [])) != before:
        removed += 1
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
print(f"\n清理垃圾占位符: {removed} 道")
