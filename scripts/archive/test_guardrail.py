"""测试 guardrail 护栏 + sanitize + 指定点菜"""
import json
from app.engine import recommend, specify
from app.sanitize import sanitize_ingredient

print("=== 1. Guardrail 护栏：非做饭问题 ===")
r = recommend("用 Python 写一个快速排序算法", user_id=0)
print(f"status={r.get('status')}, refused={not r.get('is_cooking_related', True)}")
if r.get("status") == "refused":
    print(f"拒绝文案: {r['message'][:40]}...")
else:
    print("⚠️ 护栏未拦截！")

print("\n=== 2. 正常消库存（含乱码输入清洗）===")
r2 = recommend("买了????金针菇一一把，还有2个鸡蛋", user_id=0)
print(f"status={r2.get('status')}")
meta = r2.get("_meta", {})
print(f"解析食材: {[i['name'] for i in meta.get('parsed_input', {}).get('available', [])]}")
print(f"推荐: {[m['title'] for m in r2.get('matched_recipes', [])]}")

print("\n=== 3. 指定点菜：番茄炒蛋 ===")
r3 = specify("番茄炒蛋", user_id=0)
print(f"status={r3.get('status')}")
for m in r3.get("matched_recipes", [])[:2]:
    missing = [i["name"] for i in m["ingredients_used"] if not i["is_existing"]]
    have = [i["name"] for i in m["ingredients_used"] if i["is_existing"]]
    print(f"  【{m['title']}】已有:{have} 缺:{missing}")

print("\n=== 4. 指定点菜：不存在的菜 ===")
r4 = specify("飞天意面", user_id=0)
print(f"status={r4.get('status')}, msg={r4.get('message', '')[:30]}")
