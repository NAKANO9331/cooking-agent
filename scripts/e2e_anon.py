"""匿名模式端到端验证：无 token 直接使用全功能"""
import json
import urllib.request

BASE = "http://127.0.0.1:8000"


def call(path, body=None, method=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method or ("GET" if body is None else "POST"))
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="ignore")[:200]


print("=== 1. 鉴权状态（应 auth_required=false）===")
s, r = call("/api/auth/status", method="GET")
print(s, r)

print("\n=== 2. 匿名直接推荐（无 token）===")
s, r = call("/api/recommend", {"text": "冰箱里只有2个西红柿、3个鸡蛋"})
print(s, "| 推荐:", [x["title"] for x in r.get("matched_recipes", [])][:3])

print("\n=== 3. 匿名冰箱（自动入库）===")
s, r = call("/api/fridge", method="GET")
print(s, "| 冰箱:", [(i["name"], i["amount"], i["unit"]) for i in r.get("items", [])])

print("\n=== 4. 匿名购物清单 ===")
s, r = call("/api/recommend", {"text": "冰箱里只有土豆"})
recs = r.get("matched_recipes", [])[:2]
s2, r2 = call("/api/shopping-list/generate", {"recipes": recs})
print(s2, "|", r2.get("summary"))
for cat in r2.get("categories", []):
    print(f"  {cat['icon']} {cat['category']}: {len(cat['items'])} 项")

print("\n=== 5. 匿名再次推荐（冰箱叠加）===")
s, r = call("/api/recommend", {"text": "今天买了点牛肉"})
print(s, "| fridge_used:", r.get("_meta", {}).get("fridge_used"))
print("| 推荐:", [x["title"] for x in r.get("matched_recipes", [])][:3])
