"""抽查 3688 菜谱的食材/步骤解析质量"""
import sys
sys.path.insert(0, ".")
from app.recipes import load_recipes, match_recipes

recipes = [r for r in load_recipes() if r["source"] == "3688道家常菜谱"]
print(f"3688 菜谱 {len(recipes)} 道\n")

# 食材数量分布
from collections import Counter
ing_counts = Counter(len(r["ingredients"]) for r in recipes)
print("食材数量分布:", dict(sorted(ing_counts.items())))

# 抽查 3 道完整的
import random
random.seed(1)
for r in random.sample(recipes, 3):
    print("=" * 60)
    print(f"【{r['title']}】")
    print("食材:", "、".join(f"{i['name']}{i['amount']}{i['unit']}" for i in r["ingredients"]))
    print("调料:", "、".join(f"{s['name']}{s['amount']}{s['unit']}" for s in r["seasonings"]) or "无")
    print("步骤数:", len(r["steps"]), "| 首步:", r["steps"][0]["instruction"][:40])

# 匹配测试：鸡蛋+西红柿
print("\n=== 匹配测试：鸡蛋3个+西红柿2个 ===")
demo = [{"name": "鸡蛋", "amount": "3", "unit": "个"}, {"name": "西红柿", "amount": "2", "unit": "个"}]
for m in match_recipes(demo, top_n=5):
    rec = m["recipe"]
    print(f"  {rec['title']} ({rec['source'][:8]}) | 覆盖{len(m['matched'])}/{len(rec['ingredients'])}")
