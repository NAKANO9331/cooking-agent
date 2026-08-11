"""清理 DB 孤儿行（文件已删的）"""
import sqlite3
from pathlib import Path

conn = sqlite3.connect("data/app.db")
file_ids = {f.stem for f in Path("data/recipes").glob("recipe_*.json")}
rows = conn.execute("SELECT id FROM recipes").fetchall()
orphans = [r[0] for r in rows if r[0] not in file_ids]
if orphans:
    conn.executemany("DELETE FROM recipes WHERE id=?", [(o,) for o in orphans])
    conn.commit()
    print(f"清理 DB 孤儿行 {len(orphans)} 个: {orphans}")
n = conn.execute("SELECT COUNT(*) FROM recipes").fetchone()[0]
print(f"DB 剩余 {n} 行 = 文件 {len(file_ids)} 个")
