"""测椒类家族匹配"""
import sys
sys.path.insert(0, ".")
from app.recipes import _norm, _family, match_recipes

print("_norm 红尖椒:", _norm("红尖椒"), "| 青椒:", _norm("青椒"))
print("_family 红尖椒:", _family(_norm("红尖椒")), "| 青椒:", _family(_norm("青椒")))

# 直接匹配测试
res = match_recipes(available=[{"name": "青椒", "amount": "2", "unit": "个"}],
                    top_n=3)
print("\n只用青椒推荐:")
for r in res:
    miss = [m["name"] for m in r["missing"]]
    print(f"  {r['recipe']['title']}: 缺 {miss[:3]}")
