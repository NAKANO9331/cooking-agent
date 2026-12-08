"""清理规则解析的 3688 产物（文件+DB）"""
import json
import sqlite3
from pathlib import Path

d = Path("data/recipes")
removed = 0
for f in d.glob("recipe_*.json"):
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
        if data.get("source") == "3688道家常菜谱":
            f.unlink()
            removed += 1
    except Exception:
        pass
conn = sqlite3.connect("data/app.db")
conn.execute("DELETE FROM recipes WHERE source = ?", ("3688道家常菜谱",))
conn.commit()
print(f"已清理规则产物 {removed} 道（文件+DB）")
