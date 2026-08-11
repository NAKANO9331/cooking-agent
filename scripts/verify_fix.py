"""验证修复后的 lookup"""
from app import nutrition

for n in ["酵母", "干红辣椒段", "发好的羊肚耳", "烧肉", "美乃滋", "青麦仁", "八宝料", "椰丝（沾表面）"]:
    r = nutrition.lookup(n)
    print(f"{n}: {r and r.get('kcal')}")
