"""对话列表：每个使用者的多段对话（标题、最后更新时间）

对话内容本身存在 LangGraph checkpointer（data/chat_memory.db）；这里只存「目录」，
让前端可以列出、切换、改名、删除过去的对话。
标题依第一则讯息自动产生（规则式，不额外呼叫模型），使用者可以改名。
"""
import re
import time

from app.core.auth import _connect, _lock

TITLE_MAX = 20
LIST_LIMIT = 50


def _ensure_table() -> None:
    with _lock, _connect() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS chat_threads (
            user_id INTEGER NOT NULL,
            thread_id TEXT NOT NULL,
            title TEXT NOT NULL,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL,
            PRIMARY KEY (user_id, thread_id)
        )""")
        conn.commit()


def auto_title(message: str) -> str:
    """第一则讯息 → 对话标题：照片讯息取辨识到的前几样食材，其他取第一行、去掉标点后截断"""
    text = (message or "").strip()
    first, _, rest = text.partition("\n")
    if first.startswith("[照片辨識]"):
        items = first.removeprefix("[照片辨識]").strip()
        if not items or "失敗" in items or "沒有辨識到" in items:
            return "照片辨識"
        names = [re.sub(r"[\d.]+\s*\S{0,2}$", "", x).strip() for x in items.split("、")[:3]]
        return _clip("照片：" + "、".join(n for n in names if n))
    line = re.sub(r"\s+", " ", first or rest).strip(" ，。！？?!,.")
    return _clip(line) or "新對話"


def _clip(s: str) -> str:
    return s if len(s) <= TITLE_MAX else s[:TITLE_MAX - 1] + "…"


def touch_thread(user_id: int, thread_id: str, first_message: str = "") -> dict:
    """记录一段对话有新讯息：新对话依讯息产生标题，旧对话只更新时间。回传 {thread_id, title, created}"""
    _ensure_table()
    now = time.time()
    with _lock, _connect() as conn:
        row = conn.execute("SELECT title FROM chat_threads WHERE user_id=? AND thread_id=?",
                           (user_id, thread_id)).fetchone()
        if row:
            conn.execute("UPDATE chat_threads SET updated_at=? WHERE user_id=? AND thread_id=?",
                         (now, user_id, thread_id))
            conn.commit()
            return {"thread_id": thread_id, "title": row[0], "created": False}
        title = auto_title(first_message)
        conn.execute("INSERT INTO chat_threads (user_id, thread_id, title, created_at, updated_at) "
                     "VALUES (?,?,?,?,?)", (user_id, thread_id, title, now, now))
        conn.commit()
        return {"thread_id": thread_id, "title": title, "created": True}


def ensure_thread(user_id: int, thread_id: str, first_message: str) -> None:
    """改版前就存在的对话（只有记忆、没有目录）：载入时补登记，时间不往前推"""
    _ensure_table()
    with _lock, _connect() as conn:
        if conn.execute("SELECT 1 FROM chat_threads WHERE user_id=? AND thread_id=?",
                        (user_id, thread_id)).fetchone():
            return
        now = time.time()
        conn.execute("INSERT INTO chat_threads (user_id, thread_id, title, created_at, updated_at) "
                     "VALUES (?,?,?,?,?)", (user_id, thread_id, auto_title(first_message), now, now))
        conn.commit()


def list_threads(user_id: int, limit: int = LIST_LIMIT) -> list[dict]:
    _ensure_table()
    with _lock, _connect() as conn:
        rows = conn.execute("SELECT thread_id, title, updated_at FROM chat_threads WHERE user_id=? "
                            "ORDER BY updated_at DESC LIMIT ?", (user_id, limit)).fetchall()
    return [{"thread_id": r[0], "title": r[1], "updated_at": int(r[2])} for r in rows]


def rename_thread(user_id: int, thread_id: str, title: str) -> bool:
    title = re.sub(r"\s+", " ", title or "").strip()
    if not title:
        raise ValueError("標題不能是空的")
    _ensure_table()
    with _lock, _connect() as conn:
        cur = conn.execute("UPDATE chat_threads SET title=? WHERE user_id=? AND thread_id=?",
                           (title[:40], user_id, thread_id))
        conn.commit()
        return cur.rowcount > 0


def delete_thread(user_id: int, thread_id: str) -> None:
    _ensure_table()
    with _lock, _connect() as conn:
        conn.execute("DELETE FROM chat_threads WHERE user_id=? AND thread_id=?", (user_id, thread_id))
        conn.commit()
