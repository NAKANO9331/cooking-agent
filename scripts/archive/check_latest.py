"""抽查最新产出质量"""
import json
from pathlib import Path

d = Path("data/recipes")
recipes = []
for f in d.glob("recipe_*.json"):
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        if data.get("source") == "3688道家常菜谱":
            recipes.append(data)
    except Exception:
        pass
recipes.sort(key=lambda r: r.get("title", ""))
print(f"共 {len(recipes)} 道菜谱，抽查后 3 道：")
for r in recipes[-3:]:
    print("=" * 55)
    print(f"【{r['title']}】{r['calories_kcal']}kcal | {r.get('cuisine','')} | 难度{r.get('difficulty','')}")
    ing = "、".join(f"{i['name']}{i['amount']}{i['unit']}" for i in r["ingredients"][:4])
    print(f"  食材: {ing}")
    print(f"  步骤1: {r['steps'][0]['instruction'][:50]}")

k = Path("data/kitchen_knowledge")
print(f"\n知识库 {len(list(k.glob('*.json')))} 条，抽查 3 条标题：")
for f in list(k.glob("*.json"))[:3]:
    data = json.loads(f.read_text(encoding="utf-8"))
    print(f"  【{data['title']}】{data['content'][:30]}...")
