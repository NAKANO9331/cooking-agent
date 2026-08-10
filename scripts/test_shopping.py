"""购物清单引擎自测：合并去重 + 分类分组 + Markdown"""
import sys
sys.path.insert(0, ".")
from app.shopping import generate_shopping_list, classify

# 模拟 2 道菜的推荐结果（番茄炒鸡蛋 + 宫保鸡丁，部分食材缺失）
recipes = [
    {
        "title": "番茄炒鸡蛋",
        "ingredients_used": [
            {"name": "西红柿", "amount": "200", "unit": "g", "is_existing": True},
            {"name": "鸡蛋", "amount": "2", "unit": "个", "is_existing": True},
        ],
        "seasonings": [
            {"name": "食用油", "amount": "15", "unit": "ml", "is_existing": True},
            {"name": "盐", "amount": "3", "unit": "g", "is_existing": True},
            {"name": "白糖", "amount": "5", "unit": "g", "is_existing": False, "optional": True},
        ],
    },
    {
        "title": "宫保鸡丁",
        "ingredients_used": [
            {"name": "鸡胸肉", "amount": "250", "unit": "g", "is_existing": False},
            {"name": "花生", "amount": "50", "unit": "g", "is_existing": False},
        ],
        "seasonings": [
            {"name": "白糖", "amount": "10", "unit": "g", "is_existing": False},
            {"name": "生抽", "amount": "10", "unit": "ml", "is_existing": False},
            {"name": "醋", "amount": "10", "unit": "ml", "is_existing": False},
        ],
    },
]

r = generate_shopping_list(recipes)
print("summary:", r["summary"])
print("total:", r["total_items"])
for cat in r["categories"]:
    items = ", ".join(f"{i['name']} {i['amount']}{i['unit']}{'（可选）' if i.get('optional') else ''}" for i in cat["items"])
    print(f"  {cat['icon']} {cat['category']}: {items}")

print("\n=== Markdown ===")
print(r["markdown"])

print("\n=== 分类抽查 ===")
for name in ["青椒", "五花肉", "生抽", "挂面", "苹果", "豆腐"]:
    print(f"  {name} → {classify(name)}")
