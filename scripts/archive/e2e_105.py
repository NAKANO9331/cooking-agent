"""真实 e2e：DeepSeek 解析 + 105 道菜库推荐"""
import sys
sys.path.insert(0, ".")
from app.engine import recommend

text = "我冰箱里只有：2个西红柿、3个鸡蛋、半块豆腐、还有一点猪肉末。调料有盐、生抽、食用油、蒜。厨房设备只有平底锅和电饭煲，想在20分钟内搞定晚餐，不要太辣。"
r = recommend(text, top_n=3)
print("summary:", r["summary"])
for rec in r["matched_recipes"]:
    missing = [i["name"] for i in rec["ingredients_used"] if not i["is_existing"]]
    print(f"- {rec['title']} | {rec['prep_time_minutes']}+{rec['cook_time_minutes']}分 | "
          f"{rec['calories_kcal']}kcal | 缺: {missing or '无'}")

print("\n=== 场景5: 只有鸡腿和土豆，想炖菜 ===")
r2 = recommend("冰箱里有鸡腿2个、土豆3个，想炖个菜，时间充裕", top_n=3)
for rec in r2["matched_recipes"]:
    missing = [i["name"] for i in rec["ingredients_used"] if not i["is_existing"]]
    print(f"- {rec['title']} | {rec['prep_time_minutes']}+{rec['cook_time_minutes']}分 | 缺: {missing or '无'}")
