"""验证：零缺失优先推荐"""
import json
import urllib.request

BASE = "http://127.0.0.1:8000"
req = urllib.request.Request(BASE + "/api/recommend",
                             data=json.dumps({"text": "有鸡蛋、西红柿、土豆、豆腐、青椒"}).encode("utf-8"),
                             headers={"Content-Type": "application/json"}, method="POST")
with urllib.request.urlopen(req, timeout=90) as resp:
    r = json.loads(resp.read().decode("utf-8"))

print("推荐结果（missing 数排序）:")
for m in r.get("matched_recipes", []):
    miss = [i["name"] for i in m.get("ingredients_used", []) if not i["is_existing"]]
    status = "✅ 可直接做" if not miss else f"🛒 补 {len(miss)} 样: {miss[:3]}"
    print(f"  {m['title']} [{status}]")
