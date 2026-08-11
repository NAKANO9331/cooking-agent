"""3.3 Undo 验证 v2：用冰箱真实有的食材菜谱"""
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, ".")
from app.recipes import find_by_title

BASE = "http://127.0.0.1:8000"


def call(method, path, data=None):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
    req = urllib.request.Request(BASE + path, data=body,
                                 headers={"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


print("=== 准备：清空后加 鸡蛋10 + 西红柿5 ===")
call("DELETE", "/api/fridge")
call("POST", "/api/fridge/items", {"name": "鸡蛋", "amount": "10", "unit": "个"})
call("POST", "/api/fridge/items", {"name": "西红柿", "amount": "5", "unit": "个"})
before = call("GET", "/api/fridge")["items"]
print("冰箱:", [(i["name"], i["amount"], i["unit"]) for i in before])

# 找用鸡蛋/西红柿的菜
print("\n=== 找匹配菜谱 ===")
rec = None
for title in ["炒蛋", "鸡蛋", "番茄"]:
    cands = find_by_title(title)
    for c in cands:
        ings = [i["name"] for i in c.get("ingredients", [])]
        if any("鸡" in x for x in ings) or any("蛋" in x for x in ings):
            rec = c
            print(f"选: {c['title']} 食材={ings[:5]}")
            break
    if rec:
        break

if rec:
    print(f"\n=== consume「{rec['title']}」===")
    r = call("POST", "/api/fridge/consume", {"recipe_id": rec["id"]})
    print(f"undo={r.get('undo')} 消耗={[(u.get('name'), u.get('consumed')) for u in r.get('used', [])][:6]}")
    after = call("GET", "/api/fridge")["items"]
    print("扣减后冰箱:", [(i["name"], i["amount"], i["unit"]) for i in after])

    print("\n=== Undo 撤销 ===")
    u = call("POST", "/api/undo", {})
    print(f"撤销: {u.get('status')} | {u.get('message', '')[:40]}")
    restored = call("GET", "/api/fridge")["items"]
    print("恢复后冰箱:", [(i["name"], i["amount"], i["unit"]) for i in restored])
    print(f"恢复正确: {len(restored) == len(before)}")

    print("\n=== 再撤销（应 empty）===")
    u2 = call("POST", "/api/undo", {})
    print(f"status={u2.get('status')}")

print("\n=== clear + undo ===")
call("DELETE", "/api/fridge")
print("清空后:", len(call("GET", "/api/fridge")["items"]), "种")
u3 = call("POST", "/api/undo", {})
print(f"撤销清空: {u3.get('status')} {u3.get('message', '')[:30]}")
print("恢复后:", [(i["name"], i["amount"], i["unit"]) for i in call("GET", "/api/fridge")["items"]])
