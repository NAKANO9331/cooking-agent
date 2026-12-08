"""冰箱库存端到端测试：注册→推荐(存冰箱)→二次推荐(叠加库存)→CRUD"""
import json
import urllib.request

BASE = "http://127.0.0.1:8127"


def call(path, body=None, token=None, method=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method or ("GET" if body is None else "POST"))
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return {"_http_error": e.code, "body": e.read().decode("utf-8", errors="ignore")[:200]}


print("=== 注册 ===")
r = call("/api/auth/register", {"username": "fridge_tester", "password": "secret123"})
print(r["ok"])
token = r["token"]

print("\n=== 1. 首次推荐（应存冰箱）===")
r = call("/api/recommend", {"text": "冰箱里有2个西红柿、3个鸡蛋"}, token=token)
print("推荐:", [x["title"] for x in r.get("matched_recipes", [])][:2])
print("saved_to_fridge:", r.get("_meta", {}).get("saved_to_fridge"))

print("\n=== 2. 冰箱内容 ===")
f = call("/api/fridge", token=token, method="GET")
print("冰箱:", [(i["name"], i["amount"], i["unit"]) for i in f["items"]])

print("\n=== 3. 手动添加食材 ===")
r = call("/api/fridge/items", {"name": "猪肉", "amount": "200", "unit": "g"}, token=token)
print("添加后:", [(i["name"], i["amount"]) for i in r["items"]])

print("\n=== 4. 二次推荐（只描述新买的，应自动叠加冰箱库存）===")
r = call("/api/recommend", {"text": "今天买了点牛肉"}, token=token)
print("fridge_used:", r.get("_meta", {}).get("fridge_used"))
print("推荐:", [x["title"] for x in r.get("matched_recipes", [])][:3])

print("\n=== 5. 删除食材 ===")
r = call("/api/fridge/items", {"name": "鸡蛋"}, token=token, method="DELETE")
print("删除后:", [(i["name"], i["amount"]) for i in r["items"]])

print("\n=== 6. 清空冰箱 ===")
r = call("/api/fridge", token=token, method="DELETE")
print("清空后:", r["items"])
