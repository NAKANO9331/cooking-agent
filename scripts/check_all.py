"""检查两个流水线进度与产物"""
import json
from pathlib import Path

# OCR 进度
p = json.load(open("data/source_extracted/ocr_progress.json", encoding="utf-8"))
print("=== OCR 进度 ===")
for k, v in p.items():
    done = v.get("done_pages", v.get("done", 0))
    total = v.get("total")
    print(f"  {k}: {done}/{total}")

# 结构化产物
d = Path("data/recipes")
recipes = []
for f in d.glob("recipe_*.json"):
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        if data.get("source") == "3688道家常菜谱":
            recipes.append(data)
    except Exception:
        pass
print(f"\n=== 3688 菜谱: {len(recipes)} 道 ===")
k = Path("data/kitchen_knowledge")
print(f"厨艺知识: {len(list(k.glob('*.json')))} 条")

# 抽查质量
print("\n=== 抽查 3 道 ===")
for r in recipes[:3]:
    print(f"【{r['title']}】{r['calories_kcal']}kcal 食材{len(r['ingredients'])} 调料{len(r['seasonings'])} 步骤{len(r['steps'])}")
    print("  食材:", "、".join(f"{i['name']}{i['amount']}{i['unit']}" for i in r["ingredients"][:4]))
    print("  步骤1:", r["steps"][0]["instruction"][:40])

# 知识库抽查
print("\n=== 知识库抽查 ===")
for f in list(k.glob("*.json"))[:3]:
    data = json.loads(f.read_text(encoding="utf-8"))
    print(f"【{data['title']}】{data['content'][:50]}")
