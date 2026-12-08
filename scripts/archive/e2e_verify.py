"""HTTP 全链路验证（Python 发请求，避免 PowerShell 编码问题）"""
import json
import urllib.request

BASE = "http://127.0.0.1:8000"


def post(path, data):
    req = urllib.request.Request(
        BASE + path, data=json.dumps(data, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=90) as resp:
        return json.loads(resp.read().decode("utf-8"))


print("=== 1. 指定点菜：凉拌豆腐 ===")
r = post("/api/specify", {"dish": "凉拌豆腐"})
print(f"status={r['status']}, 找到 {len(r['matched_recipes'])} 道")
for m in r["matched_recipes"][:2]:
    have = [i["name"] for i in m["ingredients_used"] if i["is_existing"]]
    miss = [i["name"] for i in m["ingredients_used"] if not i["is_existing"]]
    print(f"  【{m['title']}】{m['calories_kcal']}kcal 已有:{have} 缺:{miss}")

print("\n=== 2. 指定点菜：番茄 ===")
r = post("/api/specify", {"dish": "番茄"})
print(f"status={r['status']}, 找到 {len(r['matched_recipes'])} 道: {[m['title'] for m in r['matched_recipes'][:3]]}")

print("\n=== 3. 乱码清洗 + 推荐 ===")
r = post("/api/recommend", {"text": "买了????金针菇一一把，还有2个鸡蛋"})
print(f"status={r['status']}")
av = r.get("_meta", {}).get("parsed_input", {}).get("available", [])
print(f"解析食材: {[(i['name'], i['amount'], i['unit']) for i in av]}")
print(f"推荐: {[m['title'] for m in r.get('matched_recipes', [])][:3]}")
