"""自测：营养模块 + 匹配引擎"""
import sys
sys.path.insert(0, ".")
from app.nutrition import lookup, estimate
from app.recipes import match_recipes, load_recipes

print("菜谱数:", len(load_recipes()))
print("营养查询 番茄:", lookup("番茄"))
print("估算:", estimate([
    {"name": "西红柿", "amount": "200", "unit": "g"},
    {"name": "鸡蛋", "amount": "2", "unit": "个"},
]))

demo = [
    {"name": "西红柿", "amount": "2", "unit": "个"},
    {"name": "鸡蛋", "amount": "3", "unit": "个"},
    {"name": "豆腐", "amount": "半块", "unit": "个"},
    {"name": "猪里脊", "amount": "80", "unit": "g"},
]
print("\n=== 匹配结果（2.txt 示例）===")
for r in match_recipes(demo, seasonings=["盐", "生抽", "食用油", "大蒜"],
                       appliances=["平底锅"], time_limit_minutes=20, top_n=4):
    rec = r["recipe"]
    missing = [m["name"] for m in r["missing"]]
    miss_s = [s["name"] for s in r["missing_seasonings"]]
    print(f"{rec['title']} | score={r['score']} | 覆盖{len(r['matched'])}/{len(rec['ingredients'])} | 缺失{missing} | 缺调料{miss_s}")

print("\n=== 忌口过滤 ===")
for r in match_recipes(demo, restrictions=["香菜"]):
    print(r["recipe"]["title"], "（不应出现香菜相关菜）")
