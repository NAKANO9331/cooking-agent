"""操作日志与撤销回滚（3.3 Human-in-the-Loop & Undo）

对冰箱的写操作（consume 扣减 / clear 清空 / add 添加）记录快照日志，
支持一键 Undo 恢复上一步。
"""
import json
import time

from app.core.auth import _connect, _lock


def _ensure_table() -> None:
    with _lock, _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS operation_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                action TEXT NOT NULL,
                detail TEXT DEFAULT '',
                snapshot_before TEXT NOT NULL,
                snapshot_after TEXT NOT NULL,
                created_at INTEGER NOT NULL
            )
        """)
        conn.commit()


def log_operation(user_id: int, action: str, detail: str,
                  snapshot_before: list, snapshot_after: list) -> int:
    """记录操作日志，返回日志 id；库存没有变化时不记录（返回 0），否则撤销会还原到「没变化」的那一步
    例外：consume 同时是「最近做过的菜」的纪录，一律保留"""
    def state(items):
        return sorted((i.get("name"), str(i.get("amount")), i.get("unit")) for i in items)
    if action != "consume" and state(snapshot_before) == state(snapshot_after):
        return 0
    _ensure_table()
    with _lock, _connect() as conn:
        cur = conn.execute(
            "INSERT INTO operation_log (user_id, action, detail, snapshot_before, snapshot_after, created_at) "
            "VALUES (?,?,?,?,?,?) RETURNING id",
            (user_id, action, detail,
             json.dumps(snapshot_before, ensure_ascii=False),
             json.dumps(snapshot_after, ensure_ascii=False),
             int(time.time())))
        log_id = cur.fetchone()[0]
        conn.commit()
        return log_id


def get_history(user_id: int, limit: int = 10) -> list[dict]:
    """最近操作历史"""
    _ensure_table()
    with _lock, _connect() as conn:
        rows = conn.execute(
            "SELECT id, action, detail, snapshot_before, created_at "
            "FROM operation_log WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit)).fetchall()
    return [{"id": r[0], "action": r[1], "detail": r[2],
             "snapshot_before": json.loads(r[3] or "[]"),
             "created_at": r[4]} for r in rows]


def undo(user_id: int, log_id: int | None = None) -> dict | None:
    """撤销操作：恢复该操作前的库存快照。log_id 为空则撤销最近一条。

    返回 {action, detail, restored_items}；无操作可撤时返回 None
    """
    _ensure_table()
    # 1. 读日志（持锁）
    with _lock, _connect() as conn:
        if log_id:
            row = conn.execute(
                "SELECT id, action, detail, snapshot_before, snapshot_after FROM operation_log "
                "WHERE user_id=? AND id=?", (user_id, log_id)).fetchone()
        else:
            row = conn.execute(
                "SELECT id, action, detail, snapshot_before, snapshot_after FROM operation_log "
                "WHERE user_id=? ORDER BY id DESC LIMIT 1", (user_id,)).fetchone()
        if not row:
            return None
        log_id, action, detail, before_json, after_json = row
    # 2. 恢复快照（内部自行加锁）
    from app.kitchen.fridge import _restore_snapshot
    restored = _restore_snapshot(user_id, json.loads(before_json or "[]"))
    # 3. 删除该日志（持锁）
    with _lock, _connect() as conn:
        conn.execute("DELETE FROM operation_log WHERE id=?", (log_id,))
        conn.commit()
    return {"action": action, "detail": detail, "restored_items": restored}
