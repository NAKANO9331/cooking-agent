"""存量迁移：现有冰箱库存按新保鲜期表重算 expire_at"""
import sys
import time
from pathlib import Path

sys.path.insert(0, ".")
from app.auth import _connect, _lock
from app.fridge import _shelf_days

now = time.time()
updated = 0
with _lock, _connect() as conn:
    rows = conn.execute(
        "SELECT id, ingredient_name, updated_at FROM fridge_inventory").fetchall()
    for rid, name, updated_at in rows:
        ttl = _shelf_days(name) * 86400
        new_expire = (updated_at or now) + ttl
        conn.execute("UPDATE fridge_inventory SET expire_at=? WHERE id=?", (new_expire, rid))
        updated += 1
    conn.commit()

print(f"已迁移 {updated} 条库存的保鲜期（按食材类型）")
# 展示
rows2 = conn.execute(
    "SELECT ingredient_name, expire_at FROM fridge_inventory ORDER BY expire_at").fetchall()
for name, exp in rows2:
    remain = (exp - now) / 86400
    print(f"  {name}: 剩 {remain:.0f} 天")
