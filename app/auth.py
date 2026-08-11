"""多用户认证（MVP 最小版）：注册 / 登录 / token 会话

- SQLite 存储（users + sessions），密码 PBKDF2 加盐哈希
- 后续可平滑切 PostgreSQL
"""
import hashlib
import hmac
import os
import secrets
import sqlite3
import threading
import time
from pathlib import Path
DB_PATH = Path(__file__).resolve().parent.parent / "data" / "app.db"
_lock = threading.Lock()
SESSION_TTL = 7 * 24 * 3600  # 7 天

# 匿名模式开关：AUTH_DISABLED=1 时跳过登录注册，所有请求以访客身份（user_id=0）
AUTH_DISABLED = os.getenv("AUTH_DISABLED", "1") == "1"
ANONYMOUS_USER = {"id": 0, "username": "访客"}


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db() -> None:
    with _lock, _connect() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            created_at REAL NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            created_at REAL NOT NULL,
            expires_at REAL NOT NULL
        )""")
        # 用户数据（冰箱库存/偏好，MVP 先建表，后续填充）
        conn.execute("""CREATE TABLE IF NOT EXISTS user_profiles (
            user_id INTEGER PRIMARY KEY,
            restrictions TEXT DEFAULT '[]',
            preferences TEXT DEFAULT '{}',
            fridge TEXT DEFAULT '[]'
        )""")
        # —— 后端方案落地：recipes / fridge_inventory / shopping_lists ——
        conn.execute("""CREATE TABLE IF NOT EXISTS recipes (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            description TEXT,
            cuisine TEXT,
            prep_time_minutes INTEGER,
            cook_time_minutes INTEGER,
            servings INTEGER DEFAULT 2,
            difficulty TEXT,
            calories_kcal INTEGER,
            protein_g REAL, fat_g REAL, carbs_g REAL,
            appliances_json TEXT DEFAULT '[]',
            ingredients_json TEXT NOT NULL,
            seasonings_json TEXT NOT NULL,
            steps_json TEXT NOT NULL,
            substitutions_json TEXT DEFAULT '[]',
            tags_json TEXT DEFAULT '[]',
            source TEXT DEFAULT '',
            verified BOOLEAN DEFAULT FALSE
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS fridge_inventory (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            ingredient_name TEXT NOT NULL,
            amount REAL NOT NULL,
            unit TEXT NOT NULL,
            updated_at REAL NOT NULL,
            expire_at REAL NOT NULL
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_fridge_user ON fridge_inventory(user_id)")
        conn.execute("""CREATE TABLE IF NOT EXISTS shopping_lists (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            recipe_ids_json TEXT NOT NULL,
            merged_items_json TEXT NOT NULL,
            summary TEXT DEFAULT '',
            created_at REAL NOT NULL
        )""")


def _hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()


def register(username: str, password: str) -> dict:
    """注册。返回 {ok, message, token?}"""
    username = (username or "").strip()
    if not username or not password:
        return {"ok": False, "message": "用户名和密码不能为空"}
    if len(username) > 32 or len(password) < 6:
        return {"ok": False, "message": "用户名≤32字符，密码至少6位"}
    salt = secrets.token_hex(8)
    pwd_hash = _hash_password(password, salt)
    init_db()
    try:
        with _lock, _connect() as conn:
            cur = conn.execute(
                "INSERT INTO users (username, password_hash, salt, created_at) VALUES (?, ?, ?, ?)",
                (username, pwd_hash, salt, time.time()),
            )
            user_id = cur.lastrowid
            conn.execute("INSERT INTO user_profiles (user_id) VALUES (?)", (user_id,))
        token = _create_session(user_id)
        return {"ok": True, "message": "注册成功", "token": token, "user_id": user_id}
    except sqlite3.IntegrityError:
        return {"ok": False, "message": "用户名已被占用"}


def login(username: str, password: str) -> dict:
    """登录。返回 {ok, message, token?}"""
    username = (username or "").strip()
    init_db()
    with _lock, _connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if row is None:
        return {"ok": False, "message": "用户名或密码错误"}
    if not hmac.compare_digest(_hash_password(password, row["salt"]), row["password_hash"]):
        return {"ok": False, "message": "用户名或密码错误"}
    token = _create_session(row["id"])
    return {"ok": True, "message": "登录成功", "token": token, "user_id": row["id"]}


def _create_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = time.time()
    with _lock, _connect() as conn:
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (token, user_id, now, now + SESSION_TTL),
        )
    return token


def get_user_by_token(token: str) -> dict | None:
    """校验 token，返回用户信息或 None"""
    if not token:
        return None
    init_db()
    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT u.id, u.username FROM sessions s JOIN users u ON u.id = s.user_id "
            "WHERE s.token = ? AND s.expires_at > ?",
            (token, time.time()),
        ).fetchone()
    return dict(row) if row else None


if __name__ == "__main__":
    r1 = register("testuser", "secret123")
    print("注册:", r1["ok"], r1.get("message"))
    r2 = login("testuser", "secret123")
    print("登录:", r2["ok"], "token 前8位:", r2.get("token", "")[:8])
    me = get_user_by_token(r2.get("token", ""))
    print("鉴权:", me)
