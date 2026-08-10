"""端到端测试：注册→登录→推荐（真实 DeepSeek）"""
import json
import urllib.request

BASE = "http://127.0.0.1:8126"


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


print("=== 1. 健康检查 ===")
print(call("/api/health"))

print("\n=== 2. 注册 ===")
r = call("/api/auth/register", {"username": "chef_fan", "password": "secret123"})
print(r["ok"], r.get("message"))
token = r.get("token")

print("\n=== 3. 重复注册（应失败）===")
print(call("/api/auth/register", {"username": "chef_fan", "password": "secret123"}))

print("\n=== 4. 登录 ===")
r = call("/api/auth/login", {"username": "chef_fan", "password": "secret123"})
print(r["ok"], "token:", (r.get("token") or "")[:8] + "...")
token = r.get("token")

print("\n=== 5. 当前用户 ===")
print(call("/api/auth/me", token=token))

print("\n=== 6. 无 token 调用推荐（应 401）===")
print(call("/api/recommend", {"text": "西红柿鸡蛋"}))

print("\n=== 7. 真实推荐（DeepSeek 解析）===")
text = "我冰箱里只有：2个西红柿、3个鸡蛋、半块豆腐、还有一点猪肉末。调料有盐、生抽、食用油、蒜。厨房设备只有平底锅和电饭煲，想在20分钟内搞定晚餐，不要太辣。"
r = call("/api/recommend", {"text": text, "top_n": 3}, token=token)
if "_http_error" in r:
    print("HTTP 错误:", r)
else:
    print("summary:", r.get("summary"))
    for rec in r.get("matched_recipes", []):
        missing = [i["name"] for i in rec["ingredients_used"] if not i["is_existing"]]
        print(f"- {rec['title']} | {rec['prep_time_minutes']}+{rec['cook_time_minutes']}分钟 | "
              f"{rec['calories_kcal']}kcal | 缺: {missing or '无'}")
    print("_meta:", json.dumps(r.get("_meta", {}).get("parsed_input", {}), ensure_ascii=False)[:300])

print("\n=== 8. 菜谱库 ===")
r = call("/api/recipes", token=token, method="GET")
print("共", r.get("total"), "道:", [x["title"] for x in r.get("recipes", [])])

print("\n=== 9. 营养查询 ===")
print(call("/api/nutrition?name=" + urllib.parse.quote("番茄"), token=token, method="GET"))
