"""抽查已生成的 3688 菜谱质量"""
import json
from pathlib import Path

d = Path("data/recipes")
files = []
for f in d.glob("recipe_*.json"):
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        if data.get("source") == "3688道家常菜谱":
            files.append(data)
    except Exception:
        pass
print(f"已生成 {len(files)} 道，抽查 2 道：")
for r in files[:2]:
    print("=" * 55)
    print(f"【{r['title']}】{r['calories_kcal']}kcal")
    print("食材:", "、".join(f"{i['name']}{i['amount']}{i['unit']}" for i in r["ingredients"][:5]))
    print("调料:", "、".join(f"{s['name']}{s['amount']}{s['unit']}" for s in r["seasonings"][:5]))
    print("步骤1:", r["steps"][0]["instruction"][:45])
