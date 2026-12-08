"""查 DB 与文件差异"""
import json
import sqlite3
from pathlib import Path

conn = sqlite3.connect("data/app.db")
db_ids = {r[0] for r in conn.execute("SELECT id FROM recipes")}
file_ids = {f.stem for f in Path("data/recipes").glob("recipe_*.json")}
print(f"DB {len(db_ids)} 行 vs 文件 {len(file_ids)} 个")
extra_db = db_ids - file_ids
print(f"DB 有但文件没有: {sorted(extra_db)}")
if extra_db:
    for rid in sorted(extra_db)[:10]:
        r = conn.execute("SELECT id, title, source FROM recipes WHERE id=?", (rid,)).fetchone()
        print("  ", r)
