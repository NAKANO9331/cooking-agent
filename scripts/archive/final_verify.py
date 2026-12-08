"""收尾验证：DB 同步 + 质量抽查 + 推荐功能"""
import json
import sqlite3
import urllib.request
from collections import Counter
from pathlib import Path

# 1. DB 同步检查
conn = sqlite3.connect("data/app.db")
db_n = conn.execute("SELECT COUNT(*) FROM recipes").fetchone()[0]
file_n = len(list(Path("data/recipes").glob("recipe_*.json")))
print(f"DB {db_n} 行 vs 文件 {file_n} 个")

# 2. 质量抽查：随机 4 道（不同来源）
files = sorted(Path("data/recipes").glob("recipe_*.json"))
import random
random.seed(42)
print("\n=== 质量抽查（随机 4 道）===")
for f in random.sample(files, 4):
    d = json.loads(f.read_text(encoding="utf-8"))
    ing = len(d.get("ingredients", []))
    steps = len(d.get("steps", []))
    kcal = d.get("calories_kcal", 0)
    unk = d.get("_unknown", [])
    flag = "⚠️未知食材" if unk else "✅"
    print(f"  [{flag}] {d['title']} | {kcal}kcal | 食材{ing} 步骤{steps} | {d.get('source','')[:20]}")

# 3. 营养完整性统计
unknown_total = 0
for f in files:
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        unknown_total += len(d.get("_unknown", []))
    except Exception:
        pass
print(f"\n含未知食材的菜谱: {unknown_total} 条（占比 {unknown_total/len(files)*100:.0f}%）")

# 4. 推荐功能 HTTP 验证
def post(path, data):
    req = urllib.request.Request(
        "http://127.0.0.1:8000" + path,
        data=json.dumps(data, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=90) as resp:
        return json.loads(resp.read().decode("utf-8"))

print("\n=== 推荐功能验证 ===")
r = post("/api/recommend", {"text": "有鸡蛋、西红柿、土豆"})
print(f"推荐 {len(r.get('matched_recipes', []))} 道: {[m['title'] for m in r.get('matched_recipes', [])][:3]}")

r2 = post("/api/specify", {"dish": "麻婆豆腐"})
print(f"指定点菜「麻婆豆腐」: status={r2.get('status')} 找到 {len(r2.get('matched_recipes', []))} 道")
if r2.get("matched_recipes"):
    m = r2["matched_recipes"][0]
    print(f"  【{m['title']}】{m['calories_kcal']}kcal 缺: {[i['name'] for i in m['ingredients_used'] if not i['is_existing']][:5]}")
