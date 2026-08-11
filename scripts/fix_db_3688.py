"""清 DB 旧 3688 + 检查 JSON 标题质量"""
import json
import sqlite3
from pathlib import Path

conn = sqlite3.connect("data/app.db")
n = conn.execute("DELETE FROM recipes WHERE source = ?", ("3688道家常菜谱",)).rowcount
conn.commit()
print(f"DB 已删除旧 3688 菜谱: {n} 道")

d = Path("data/recipes")
files = []
for f in d.glob("recipe_*.json"):
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        if data.get("source") == "3688道家常菜谱":
            files.append((f, data))
    except Exception:
        pass
print(f"JSON 里 3688 菜谱文件: {len(files)}")
bad = 0
for f, data in files:
    t = data.get("title", "")
    if len(t) > 14 or any(v in t for v in ["洗净", "切", "放", "将", "焯", "锅", "备", "用"]):
        bad += 1
        if bad <= 5:
            print(f"  BAD标题: {t[:35]}")
print(f"标题异常: {bad}/{len(files)}")
# 正常示例
for f, data in files[:3]:
    if data.get("title") and len(data["title"]) <= 14:
        print(f"  OK示例: {data['title']} | 食材{len(data['ingredients'])} | 步骤{len(data['steps'])}")
