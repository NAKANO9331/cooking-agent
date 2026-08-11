"""3.3 HITL + Undo 全链路验证"""
import json
import urllib.request

BASE = "http://127.0.0.1:8000"


def call(method, path, data=None):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
    req = urllib.request.Request(BASE + path, data=body,
                                 headers={"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


print("=== 1. 准备：加食材 ===")
call("POST", "/api/fridge/items", {"name": "鸡蛋", "amount": "10", "unit": "个"})
call("POST", "/api/fridge/items", {"name": "西红柿", "amount": "5", "unit": "个"})
print("冰箱:", call("GET", "/api/fridge")["items"])

print("\n=== 2. consume 扣减（番茄炒蛋）===")
r = call("POST", "/api/fridge/consume", {"recipe_id": "recipe_001"}) if False else None
# 找一个实际存在的菜
from app.recipes import find_by_title
recs = find_by_title("番茄")
print(f"候选菜: {[r['title'] for r in recs[:3]]}")
if recs:
    rid = recs[0]["id"]
    r = call("POST", "/api/fridge/consume", {"recipe_id": rid})
    print(f"扣减: undo={r.get('undo')} 消耗={[u.get('name') for u in r.get('used', [])]}")
    print("冰箱:", call("GET", "/api/fridge")["items"])

print("\n=== 3. 历史 ===")
h = call("GET", "/api/history")["history"]
print(f"历史 {len(h)} 条: {[(x['action'], x['detail'][:20]) for x in h]}")

print("\n=== 4. Undo 撤销 ===")
u = call("POST", "/api/undo", {})
print(f"撤销: {u.get('status')} {u.get('message', '')[:40]}")
print("冰箱(恢复后):", call("GET", "/api/fridge")["items"])

print("\n=== 5. 再撤销（应 empty）===")
u2 = call("POST", "/api/undo", {})
print(f"再撤销: {u2.get('status')}")

print("\n=== 6. clear + undo ===")
call("DELETE", "/api/fridge")
print("清空后:", call("GET", "/api/fridge")["items"])
u3 = call("POST", "/api/undo", {})
print(f"撤销清空: {u3.get('status')} {u3.get('message', '')[:30]}")
print("恢复后:", call("GET", "/api/fridge")["items"])
