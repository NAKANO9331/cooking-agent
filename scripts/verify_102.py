"""102 道菜谱库效果验证"""
import sys
sys.path.insert(0, ".")
from app.recipes import match_recipes, load_recipes

recipes = load_recipes()
print(f"菜谱库: {len(recipes)} 道")
from collections import Counter
print("菜系分布:", dict(Counter(r["cuisine"] for r in recipes)))
print("难度分布:", dict(Counter(r["difficulty"] for r in recipes)))
print("总时长分布: 快手(<=20min):", sum(1 for r in recipes if r["prep_time_minutes"]+r["cook_time_minutes"]<=20))

print("\n=== 场景1: 冰箱只有鸡蛋+西红柿 ===")
demo1 = [{"name": "鸡蛋", "amount": "3", "unit": "个"}, {"name": "西红柿", "amount": "2", "unit": "个"}]
for r in match_recipes(demo1, time_limit_minutes=15, top_n=3):
    rec = r["recipe"]
    missing = [m["name"] for m in r["missing"]]
    print(f"  {rec['title']} | {rec['prep_time_minutes']}+{rec['cook_time_minutes']}分 | {rec['calories_kcal']}kcal | 缺:{missing or '无'}")

print("\n=== 场景2: 鸡肉+土豆+胡萝卜（炖菜倾向）===")
demo2 = [{"name": "鸡腿", "amount": "500", "unit": "g"}, {"name": "土豆", "amount": "2", "unit": "个"}, {"name": "胡萝卜", "amount": "1", "unit": "根"}]
for r in match_recipes(demo2, time_limit_minutes=40, top_n=3):
    rec = r["recipe"]
    missing = [m["name"] for m in r["missing"]]
    print(f"  {rec['title']} | {rec['prep_time_minutes']}+{rec['cook_time_minutes']}分 | 缺:{missing or '无'}")

print("\n=== 场景3: 猪肉+豆腐+大蒜 忌口香菜 ===")
demo3 = [{"name": "猪肉", "amount": "200", "unit": "g"}, {"name": "豆腐", "amount": "300", "unit": "g"}]
for r in match_recipes(demo3, restrictions=["香菜"], top_n=3):
    rec = r["recipe"]
    print(f"  {rec['title']} | 覆盖{len(r['matched'])}/{len(rec['ingredients'])} | 缺:{[m['name'] for m in r['missing']] or '无'}")
