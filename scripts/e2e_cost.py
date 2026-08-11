"""3.4 伙食账本验证"""
import json
import urllib.request
from urllib.parse import quote

BASE = "http://127.0.0.1:8000"


def call(method, path, data=None):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
    req = urllib.request.Request(BASE + path, data=body,
                                 headers={"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


print("=== 1. 推荐带成本 ===")
r = call("POST", "/api/recommend", {"text": "有鸡蛋、豆腐、西红柿"})
for m in r.get("matched_recipes", [])[:3]:
    c = m.get("_cost", {})
    print(f"  {m['title']}: 💰 {c.get('per_serving')} 元/份 | {m['calories_kcal']}kcal")

print("\n=== 2. 菜单成本 API ===")
recs = r.get("matched_recipes", [])[:2]
c = call("POST", "/api/cost/menu", {"recipes": recs})
print(f"合计 {c['total_cost']} 元 | 人均 {c['per_person']} 元 | {c['suggestion']}")

print("\n=== 3. 均价表 ===")
p = call("GET", "/api/prices")["prices"]
print(f"均价表 {len(p)} 种食材，样例: 西红柿{p.get('西红柿')} 鸡蛋{p.get('鸡蛋')} 猪肉{p.get('猪肉')}")

print("\n=== 4. 周账本 ===")
w = call("GET", "/api/budget/weekly")
print(f"近7天: {w['total_lists']} 次清单 / {w['total_items']} 条目")
