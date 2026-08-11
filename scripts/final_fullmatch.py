"""最终验证：零缺失优先 + 家族匹配"""
import json
import urllib.request

BASE = "http://127.0.0.1:8000"


def recommend(text):
    req = urllib.request.Request(BASE + "/api/recommend",
                                 data=json.dumps({"text": text}).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=90) as resp:
        return json.loads(resp.read().decode("utf-8"))


for text in ["有鸡蛋、西红柿、土豆、豆腐、青椒", "有猪肉、青椒、土豆", "有鸡蛋、菠菜、豆腐"]:
    r = recommend(text)
    print(f"「{text[:20]}」:")
    for m in r.get("matched_recipes", []):
        miss = [i["name"] for i in m.get("ingredients_used", []) if not i["is_existing"]]
        status = "✅ 可直接做" if not miss else f"🛒 补{len(miss)}样"
        print(f"  {m['title']} [{status}]{' 缺:' + ','.join(miss) if miss else ''}")
    print()
