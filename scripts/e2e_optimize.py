"""优化 1.0 全链路验证"""
import json
import urllib.request
from urllib.parse import quote

BASE = "http://127.0.0.1:8000"


def call(method, path, data=None):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
    req = urllib.request.Request(BASE + path, data=body,
                                 headers={"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=90) as resp:
        return json.loads(resp.read().decode("utf-8"))


print("=== 1. 推荐带膳食分 ===")
r = call("POST", "/api/recommend", {"text": "有鸡蛋、豆腐、西红柿、猪肉"})
for m in r.get("matched_recipes", []):
    print(f"  {m['title']}: 💰{m.get('_cost', {}).get('per_serving')}元/份 🥗膳食{m.get('_diet', {}).get('score')}分({m.get('_diet', {}).get('level')})")
meta = r.get("_meta", {})
print(f"口感平衡: {meta.get('texture_balance', {}).get('note')}")
print(f"季节平替: {len(meta.get('seasonal', []))} 条")

print("\n=== 2. 翻车救场 ===")
for p in ["菜做咸了", "太辣了", "汤太稀"]:
    rr = call("GET", "/api/rescue?problem=" + quote(p))
    fixes = rr["results"][0]["fixes"][:2] if rr.get("results") else []
    print(f"  「{p}」→ {fixes}")

print("\n=== 3. 膳食分 API ===")
recs = r.get("matched_recipes", [])[:2]
s = call("POST", "/api/diet-score", {"recipes": recs})
for x in s.get("scores", []):
    print(f"  {x['title']}: {x['score']}分 {x['level']}")

print("\n=== 4. 季节平替 API ===")
se = call("POST", "/api/seasonal", {"recipes": recs})
for s_ in se.get("suggestions", [])[:3]:
    print(f"  {s_['ingredient']}: {s_['hint']}")

print("\n=== 5. 战报 API ===")
if recs:
    rep = call("POST", "/api/cook-report", {"recipe_id": recs[0]["id"]})
    print(f"  {rep['cheer']}")
