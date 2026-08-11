"""分解椒盐小土豆的热量来源"""
import sys
sys.path.insert(0, ".")
from app import nutrition

print("营养表相关食材:")
for name in ["云南小土豆", "土豆", "小土豆", "葱", "姜", "彩椒", "椒盐"]:
    nut = nutrition.lookup(name)
    print(f"  {name}: {nut}")

print("\n估算分解:")
items = [
    {"name": "云南小土豆", "amount": "500", "unit": "g"},
    {"name": "葱", "amount": "5", "unit": "g"},
    {"name": "姜", "amount": "5", "unit": "g"},
    {"name": "彩椒", "amount": "10", "unit": "g"},
]
for it in items:
    est = nutrition.estimate([it])
    print(f"  {it['name']} {it['amount']}{it['unit']} → {est['kcal']}kcal (unknown={est['unknown']})")

full = nutrition.estimate(items)
print(f"\n总计: {full['kcal']}kcal, unknown={full['unknown']}")

# 检查 nutrition.py 的 estimate 实现
import inspect
print("\nestimate 签名:", inspect.signature(nutrition.estimate))
