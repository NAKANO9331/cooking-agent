"""最终全链路验证"""
import json
import sqlite3
import urllib.request
from pathlib import Path

# DB 同步
conn = sqlite3.connect("data/app.db")
db_n = conn.execute("SELECT COUNT(*) FROM recipes").fetchone()[0]
file_n = len(list(Path("data/recipes").glob("recipe_*.json")))
print(f"DB {db_n} 行 vs 文件 {file_n} 个 {'✅' if db_n == file_n else '⚠️'}")

# 营养完整性
unk = sum(1 for f in Path("data/recipes").glob("recipe_*.json")
          if json.loads(f.read_text(encoding="utf-8")).get("_unknown"))
print(f"营养完整: {file_n - unk}/{file_n} 道 ({100 * (file_n - unk) / file_n:.1f}%)")

# 热量分布抽查
import random, statistics
random.seed(7)
rows = []
for f in Path("data/recipes").glob("recipe_*.json"):
    try:
        rows.append(json.loads(f.read_text(encoding="utf-8")))
    except Exception:
        pass
kcls = [r["calories_kcal"] for r in rows]
print(f"热量: 中位 {statistics.median(kcls):.0f} | 均值 {statistics.mean(kcls):.0f} | 范围 {min(kcls)}-{max(kcls)}")
print("\n=== 质量抽查 4 道 ===")
for r in random.sample(rows, 4):
    print(f"  【{r['title']}】{r['calories_kcal']}kcal 食材{len(r['ingredients'])} 步骤{len(r['steps'])} | {r.get('source','')[:18]}")


def post(path, data):
    req = urllib.request.Request(
        "http://127.0.0.1:8000" + path,
        data=json.dumps(data, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=90) as resp:
        return json.loads(resp.read().decode("utf-8"))


print("\n=== 功能验证 ===")
r = post("/api/recommend", {"text": "有鸡蛋、西红柿、土豆、青椒"})
print(f"消库存推荐: {[m['title'] for m in r.get('matched_recipes', [])][:3]}")
r2 = post("/api/specify", {"dish": "宫保鸡丁"})
ms = r2.get("matched_recipes", [])
print(f"指定点菜「宫保鸡丁」: {len(ms)} 道")
if ms:
    m = ms[0]
    miss = [i["name"] for i in m["ingredients_used"] if not i["is_existing"]][:6]
    print(f"  【{m['title']}】{m['calories_kcal']}kcal 缺: {miss}")
r3 = post("/api/recommend", {"text": "帮我写一首诗"})
print(f"护栏(写诗): status={r3.get('status')}")
