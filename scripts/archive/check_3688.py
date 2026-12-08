"""抽查 3688 生成的菜谱质量"""
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from app.recipes import load_recipes

recipes = load_recipes()
from_3688 = [r for r in recipes if r.get("source") == "3688道家常菜谱"]
print(f"3688 来源菜谱: {len(from_3688)} 道")
print(f"库总量: {len(recipes)}")

# 抽查 3 道
for r in from_3688[:3]:
    print("=" * 60)
    print(f"【{r['title']}】{r['cuisine']} | {r['calories_kcal']}kcal | verified={r['verified']}")
    print("食材:", "、".join(f"{i['name']}{i['amount']}{i['unit']}" for i in r["ingredients"][:6]))
    print("调料:", "、".join(f"{s['name']}{s['amount']}{s['unit']}" for s in r["seasonings"][:6]))
    print("步骤:")
    for s in r["steps"][:4]:
        print(f"  {s['step_number']}. {s['instruction'][:50]}")
    if r.get("_unknown_note"):
        print(f"  (营养未知: {r['_unknown_note']})")

# 无步骤的检查
no_step = [r["title"] for r in from_3688 if len(r["steps"]) < 2]
print(f"\n无步骤(<2)的: {len(no_step)} 道: {no_step[:10]}")
