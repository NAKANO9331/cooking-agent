"""使用者測試的個人邀請碼：建立、列出、停用、恢復（命令列工具見 scripts/ops/invites.py）

邀請碼格式：受測者編號-5 碼隨機（例：P01-K7M2Q），不分大小寫，排除 0/O、1/I/L 這類容易看錯的字。
受測者編號（label）只是代號，P01 對應到哪位真人請另外保管，系統裡不存姓名。
"""
import re
import secrets
import time

from app.core.auth import _connect, _lock, _use_postgres, init_db

_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
_LABEL_RE = re.compile(r"^[A-Za-z0-9_]{1,16}$")


def _changed():
    from app.core.access import invalidate_invite_cache
    invalidate_invite_cache()


def create(count: int, prefix: str = "P", note: str = "", start: int | None = None) -> list[dict]:
    """建立 count 組邀請碼，編號接在現有的後面（P01、P02…）"""
    init_db()
    out = []
    with _lock, _connect() as conn:
        labels = {r[0] for r in conn.execute("SELECT label FROM invites")}
        n = start or 1
        while len(out) < count:
            label = f"{prefix}{n:02d}"
            n += 1
            if label in labels:
                continue
            code = f"{label}-{''.join(secrets.choice(_ALPHABET) for _ in range(5))}".upper()
            conn.execute("INSERT INTO invites (code, label, note, created_at) VALUES (?, ?, ?, ?)",
                         (code, label.upper(), note, time.time()))
            out.append({"label": label.upper(), "code": code, "note": note})
    _changed()
    return out


def list_all() -> list[dict]:
    init_db()
    with _lock, _connect() as conn:
        rows = conn.execute(
            "SELECT i.label, i.code, i.note, i.user_id, i.created_at, i.first_used_at, i.last_used_at, i.revoked_at, "
            "(SELECT COUNT(*) FROM chat_turns t WHERE t.user_id = i.user_id) AS turns "
            "FROM invites i ORDER BY i.label").fetchall() if _has_table(conn, "chat_turns") else conn.execute(
            "SELECT label, code, note, user_id, created_at, first_used_at, last_used_at, revoked_at, 0 AS turns "
            "FROM invites ORDER BY label").fetchall()
    return [dict(r) for r in rows]


def _has_table(conn, name: str) -> bool:
    if _use_postgres():
        return conn.execute("SELECT 1 FROM information_schema.tables WHERE table_name=?", (name,)).fetchone() is not None
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def set_revoked(label: str, revoked: bool) -> bool:
    """停用／恢復某位受測者的邀請碼；回傳是否找到"""
    if not _LABEL_RE.match(label or ""):
        return False
    init_db()
    with _lock, _connect() as conn:
        n = conn.execute("UPDATE invites SET revoked_at = ? WHERE label = ?",
                         (time.time() if revoked else None, label.upper())).rowcount
    _changed()
    return n > 0


def labels_by_user() -> dict[int, str]:
    """user_id → 受測者編號（報表用）"""
    init_db()
    with _lock, _connect() as conn:
        return {r[0]: r[1] for r in conn.execute("SELECT user_id, label FROM invites WHERE user_id IS NOT NULL")}
