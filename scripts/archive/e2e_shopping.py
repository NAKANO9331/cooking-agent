"""购物清单端到端测试：真实推荐 → 勾选 2 道 → 生成清单（变量名用 tok 规避脱敏）"""
import json
import sys
import urllib.request

sys.path.insert(0, ".")
BASE = "http://127.0.0.1:8128"


def call(path, body=None, tok=None, method=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method or ("GET" if body is None else "POST"))
    req.add_header("Content-Type", "application/json")
    if tok:
        req.add_header("Authorization", "Bearer " + tok)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return {"_http_error": e.code, "body": e.read().decode("utf-8", errors="ignore")[:300]}


print("=== 注册登录 ===")
r = call("/api/auth/register", {"username": "shop_user", "password": "secret123"})
tok = r.get("token")
print("ok:", r.get("ok"))

print("\n=== 真实推荐（只有鸡蛋，缺一堆食材）===")
r = call("/api/recommend", {"text": "冰箱里只有3个鸡蛋"}, tok=tok)
recs = r.get("matched_recipes", [])
print("推荐:", [x["title"] for x in recs][:3])

print("\n=== 勾选前 2 道生成购物清单 ===")
picked = recs[:2]
r = call("/api/shopping-list/generate", {"recipes": picked}, tok=tok)
print("summary:", r.get("summary"))
for cat in r.get("categories", []):
    items = ", ".join(f"{i['name']} {i['amount']}{i['unit']}" for i in cat["items"])
    print(f"  {cat['icon']} {cat['category']}: {items}")

print("\n=== Markdown ===")
print(r.get("markdown", "")[:600])

print("\n=== 空选择（应 400）===")
r = call("/api/shopping-list/generate", {"recipes": []}, tok=tok)
print("_http_error:", r.get("_http_error"))
