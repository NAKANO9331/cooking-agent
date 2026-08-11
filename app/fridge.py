"""冰箱库存：fridge_inventory 关系表（对应后端方案）

- 每行一个食材（user_id, ingredient_name, amount, unit, updated_at, expire_at）
- expire_at = 入库时间 + 14 天，查询时过滤过期并清理
- 旧版 user_profiles.fridge JSON 数据自动迁移
"""
import json
import time
from pathlib import Path

from app.auth import _connect, _lock

FRIDGE_TTL = 14 * 24 * 3600  # 默认保鲜期（未收录食材兜底）


def _migrate_legacy(user_id: int) -> None:
    """迁移旧版 user_profiles.fridge JSON → fridge_inventory（幂等）"""
    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT fridge FROM user_profiles WHERE user_id = ?", (user_id,)
        ).fetchone()
        if row is None:
            return
        try:
            items = json.loads(row["fridge"] or "[]")
        except json.JSONDecodeError:
            items = []
        if not items:
            return
        now = time.time()
        for it in items:
            name = (it.get("name") or "").strip()
            if not name:
                continue
            conn.execute(
                """INSERT INTO fridge_inventory (user_id, ingredient_name, amount, unit, updated_at, expire_at)
                   VALUES (?,?,?,?,?,?)""",
                (user_id, name, _to_float(it.get("amount")), it.get("unit") or "g",
                 now, now + FRIDGE_TTL),
            )
        # 清掉旧 JSON，避免重复迁移
        conn.execute("UPDATE user_profiles SET fridge = '[]' WHERE user_id = ?", (user_id,))


def _to_float(v, default: float = 1.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _cleanup_expired(conn, user_id: int) -> None:
    conn.execute("DELETE FROM fridge_inventory WHERE user_id = ? AND expire_at < ?",
                 (user_id, time.time()))


def _restore_snapshot(user_id: int, items: list) -> list:
    """恢复库存快照（Undo 用）：全量替换"""
    with _lock, _connect() as conn:
        conn.execute("DELETE FROM fridge_inventory WHERE user_id = ?", (user_id,))
        now = time.time()
        for it in items:
            expire = it.get("expire_at") or (now + 14 * 86400)
            conn.execute(
                "INSERT OR REPLACE INTO fridge_inventory "
                "(user_id, ingredient_name, amount, unit, updated_at, expire_at) "
                "VALUES (?,?,?,?,?,?)",
                (user_id, it.get("name", ""), float(it.get("amount", 0) or 0),
                 it.get("unit", "g"), now, expire))
        conn.commit()
    return [{"name": it.get("name"), "amount": it.get("amount"), "unit": it.get("unit")} for it in items]


def get_fridge(user_id: int) -> list[dict]:
    """读取未过期库存（含旧数据迁移）"""
    with _lock, _connect() as conn:
        row = conn.execute("SELECT 1 FROM fridge_inventory WHERE user_id = ? LIMIT 1", (user_id,)).fetchone()
    if row is None:
        _migrate_legacy(user_id)
    with _lock, _connect() as conn:
        _cleanup_expired(conn, user_id)
        rows = conn.execute(
            "SELECT ingredient_name, amount, unit, updated_at, expire_at "
            "FROM fridge_inventory WHERE user_id = ? ORDER BY ingredient_name",
            (user_id,),
        ).fetchall()
    return [
        {"name": r[0], "amount": _fmt(r[1]), "unit": r[2], "added_at": r[3], "expire_at": r[4]}
        for r in rows
    ]


def _fmt(n: float) -> str:
    if abs(n - round(n)) < 0.05:
        return str(int(round(n)))
    return f"{n:.1f}"


def _shelf_days(name: str) -> int:
    """食材保鲜期（天）：按 shelf_life.json 精确/别名/分类匹配，默认 FRIDGE_TTL"""
    try:
        import json as _json
        data = _json.loads((Path(__file__).resolve().parent.parent / "data" / "shelf_life.json").read_text(encoding="utf-8"))
    except Exception:
        return FRIDGE_TTL
    if name in data and isinstance(data[name], (int, float)):
        return int(data[name])
    # 别名归一后查
    try:
        from app.nutrition import ALIASES
        canon = ALIASES.get(name)
        if canon and canon in data and isinstance(data[canon], (int, float)):
            return int(data[canon])
    except Exception:
        pass
    # 分类匹配
    cats = data.get("_categories", {})
    for kw, days in cats.items():
        if kw in name:
            return int(days)
    return FRIDGE_TTL // 86400  # 默认 14 天


def add_item(user_id: int, name: str, amount, unit: str = "g") -> list[dict]:
    """添加/更新食材：同名同单位累加；不同单位覆盖
    保鲜期按食材类型计算（shelf_life.json，FDA/权威来源）"""
    name = (name or "").strip()
    if not name:
        raise ValueError("食材名不能为空")
    now = time.time()
    amt = _to_float(amount)
    unit = unit or "g"
    ttl = _shelf_days(name) * 86400
    with _lock, _connect() as conn:
        _cleanup_expired(conn, user_id)
        row = conn.execute(
            "SELECT id, amount, unit FROM fridge_inventory WHERE user_id = ? AND ingredient_name = ?",
            (user_id, name),
        ).fetchone()
        if row and row[2] == unit:
            conn.execute(
                "UPDATE fridge_inventory SET amount = ?, updated_at = ?, expire_at = ? WHERE id = ?",
                (row[1] + amt, now, now + ttl, row[0]),
            )
        elif row:
            conn.execute(
                "UPDATE fridge_inventory SET amount = ?, unit = ?, updated_at = ?, expire_at = ? WHERE id = ?",
                (amt, unit, now, now + ttl, row[0]),
            )
        else:
            conn.execute(
                "INSERT INTO fridge_inventory (user_id, ingredient_name, amount, unit, updated_at, expire_at) "
                "VALUES (?,?,?,?,?,?)",
                (user_id, name, amt, unit, now, now + ttl),
            )
    return get_fridge(user_id)


def remove_item(user_id: int, name: str) -> list[dict]:
    with _lock, _connect() as conn:
        conn.execute("DELETE FROM fridge_inventory WHERE user_id = ? AND ingredient_name = ?",
                     (user_id, name))
    return get_fridge(user_id)


def clear(user_id: int) -> None:
    with _lock, _connect() as conn:
        conn.execute("DELETE FROM fridge_inventory WHERE user_id = ?", (user_id,))


def merge_available(user_id: int, available: list[dict]) -> list[dict]:
    """把新食材合并进冰箱（同名同单位累加）"""
    for a in available:
        name = (a.get("name") or "").strip()
        if not name:
            continue
        add_item(user_id, name, a.get("amount") or 1, str(a.get("unit") or "g"))
    return get_fridge(user_id)


def consume(user_id: int, recipe: dict) -> dict:
    """按菜谱消耗主食材：扣减冰箱库存，扣完自动删除。

    单位统一换算（grams_of）：冰箱「西红柿 2 个」可扣菜谱「西红柿 200g」。
    返回 {consumed: [...], removed: [...], fridge: [...]}
    只扣主食材（葱姜蒜等常备调料不扣）
    """
    from app.nutrition import grams_of
    from app.recipes import PANTRY

    consumed, removed = [], []
    for ing in recipe.get("ingredients", []):
        name = ing["name"]
        if name in PANTRY:
            continue
        try:
            need_amount = float(ing["amount"])
        except (TypeError, ValueError):
            continue
        need_g = grams_of(name, need_amount, ing.get("unit", "g"))
        if need_g <= 0:
            continue
        with _lock, _connect() as conn:
            row = conn.execute(
                "SELECT id, amount, unit FROM fridge_inventory WHERE user_id = ? AND ingredient_name = ?",
                (user_id, name),
            ).fetchone()
            if row is None:
                continue  # 冰箱里没有，跳过
            have_g = grams_of(name, row[1], row[2])
            if have_g <= 0:
                continue
            if have_g <= need_g:
                # 库存不够或刚好：整条删除
                conn.execute("DELETE FROM fridge_inventory WHERE id = ?", (row[0],))
                removed.append({"name": name, "amount": _fmt(row[1]), "unit": row[2], "reason": "用完"})
            else:
                # 扣减后转回原单位存储
                remaining = (have_g - need_g) / grams_of(name, 1, row[2])
                conn.execute("UPDATE fridge_inventory SET amount = ? WHERE id = ?", (remaining, row[0]))
                consumed.append({"name": name, "consumed": _fmt(need_g) + "g",
                                 "remaining": _fmt(remaining) + row[2]})
    return {"consumed": consumed, "removed": removed, "fridge": get_fridge(user_id)}
