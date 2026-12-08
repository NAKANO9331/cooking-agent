"""多用户认证（MVP 最小版）：注册 / 登录 / token 会话

- SQLite 存储（users + sessions），密码 PBKDF2 加盐哈希
- 后续可平滑切 PostgreSQL
"""
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import threading
import time
from pathlib import Path

DB_PATH = Path(os.getenv("APP_DB_PATH") or Path(__file__).resolve().parent.parent / "data" / "app.db")
_lock = threading.Lock()
_postgres_pool_lock = threading.Lock()
_postgres_pool = None
SESSION_TTL = 7 * 24 * 3600  # 7 天

# 匿名模式开关：AUTH_DISABLED=1 时跳过登录注册，所有请求以访客身份（user_id=0）
AUTH_DISABLED = os.getenv("AUTH_DISABLED", "1") == "1"
ANONYMOUS_USER = {"id": 0, "username": "访客"}


class _PostgresRow(dict):
    def __init__(self, columns, values):
        super().__init__(zip(columns, values))
        self._values = values

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


class _PostgresCursor:
    def __init__(self, cursor):
        self._cursor = cursor

    @property
    def rowcount(self):
        return self._cursor.rowcount

    def _row(self, values):
        if values is None:
            return None
        columns = [column.name for column in self._cursor.description]
        return _PostgresRow(columns, values)

    def fetchone(self):
        return self._row(self._cursor.fetchone())

    def fetchall(self):
        return [self._row(row) for row in self._cursor.fetchall()]

    def __iter__(self):
        for row in self._cursor:
            yield self._row(row)


class _PostgresConnection:
    def __init__(self, connection):
        self._connection = connection

    def execute(self, sql, parameters=()):
        try:
            return _PostgresCursor(self._connection.execute(_prepare_postgres_sql(sql), parameters))
        except Exception as exc:
            if getattr(exc, "sqlstate", "").startswith("23"):
                raise sqlite3.IntegrityError(str(exc)) from exc
            raise

    def commit(self):
        self._connection.commit()

    def rollback(self):
        self._connection.rollback()


def _prepare_postgres_sql(sql: str) -> str:
    ignored_conflict = bool(re.match(r"\s*INSERT\s+OR\s+IGNORE\s+INTO\b", sql, re.IGNORECASE))
    sql = re.sub(r"\bINSERT\s+OR\s+IGNORE\s+INTO\b", "INSERT INTO", sql, flags=re.IGNORECASE)
    sql = re.sub(r"\bINTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT\b",
                 "BIGSERIAL PRIMARY KEY", sql, flags=re.IGNORECASE)
    sql = sql.replace("?", "%s")
    if ignored_conflict:
        sql = sql.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
    return sql


class _PostgresLease:
    def __init__(self, pool):
        self._context = pool.connection()

    def __enter__(self):
        self._connection = self._context.__enter__()
        return _PostgresConnection(self._connection)

    def __exit__(self, exc_type, exc_value, traceback):
        return self._context.__exit__(exc_type, exc_value, traceback)


def _use_postgres() -> bool:
    return os.getenv("DB_BACKEND", "").lower() == "postgres" or bool(os.getenv("DATABASE_URL"))


def _postgres_conninfo() -> str:
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    from psycopg.conninfo import make_conninfo
    return make_conninfo(
        host=os.getenv("PGHOST", ""),
        port=os.getenv("PGPORT", "5432"),
        dbname=os.getenv("PGDATABASE", ""),
        user=os.getenv("PGUSER", ""),
        password=os.getenv("PGPASSWORD", ""),
    )


def _get_postgres_pool():
    global _postgres_pool
    if _postgres_pool is None:
        with _postgres_pool_lock:
            if _postgres_pool is None:
                from psycopg_pool import ConnectionPool

                conninfo = _postgres_conninfo()
                _postgres_pool = ConnectionPool(
                    conninfo, min_size=1, max_size=int(os.getenv("DB_POOL_SIZE", "5")), open=True)
    return _postgres_pool


def close_database_pool() -> None:
    global _postgres_pool
    with _postgres_pool_lock:
        if _postgres_pool is not None:
            _postgres_pool.close()
            _postgres_pool = None


def _connect():
    if _use_postgres():
        return _PostgresLease(_get_postgres_pool())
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
        # 使用者测试：每位受测者一组邀请码（label 是受测者编号，例如 P01；不存真实姓名）
        conn.execute("""CREATE TABLE IF NOT EXISTS invites (
            code TEXT PRIMARY KEY,
            label TEXT UNIQUE NOT NULL,
            note TEXT DEFAULT '',
            user_id INTEGER,
            created_at REAL NOT NULL,
            first_used_at REAL,
            last_used_at REAL,
            revoked_at REAL
        )""")
        # 免登入模式：每台装置（浏览器产生的匿名 client id）对应一个访客帐号
        conn.execute("""CREATE TABLE IF NOT EXISTS guest_clients (
            client_key TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            created_at REAL NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS shopping_lists (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            recipe_ids_json TEXT NOT NULL,
            merged_items_json TEXT NOT NULL,
            summary TEXT DEFAULT '',
            created_at REAL NOT NULL
        )""")
        # 扫条码：Open Food Facts 查询快取（found=0 是查不到，短期快取避免重复查）
        conn.execute("""CREATE TABLE IF NOT EXISTS barcode_products (
            code TEXT PRIMARY KEY,
            found INTEGER NOT NULL,
            product_name TEXT DEFAULT '',
            ingredient TEXT DEFAULT '',
            amount REAL,
            unit TEXT DEFAULT '',
            fetched_at REAL NOT NULL
        )""")
        # 扫条码：使用者确认过的「条码 → 食材」（amount 为空 = 沿用资料库的包装容量）
        conn.execute("""CREATE TABLE IF NOT EXISTS user_barcodes (
            user_id INTEGER NOT NULL,
            code TEXT NOT NULL,
            ingredient TEXT NOT NULL,
            amount REAL,
            unit TEXT DEFAULT '',
            updated_at REAL NOT NULL,
            PRIMARY KEY (user_id, code)
        )""")


def get_or_create_guest(client_id: str) -> dict:
    """免登入模式下，依装置的匿名 client id 取得（或建立）专属访客帐号

    client id 是浏览器随机产生的，只存 SHA-256；访客帐号的密码栏位是无法登入的占位值。
    """
    key = hashlib.sha256(f"guest:{client_id}".encode()).hexdigest()
    init_db()
    with _lock, _connect() as conn:
        row = conn.execute("SELECT user_id FROM guest_clients WHERE client_key = ?", (key,)).fetchone()
        if row:
            return {"id": row[0], "username": "访客"}
        cur = conn.execute(
            "INSERT INTO users (username, password_hash, salt, created_at) VALUES (?, ?, ?, ?) RETURNING id",
            (f"guest-{key[:16]}", "!", "", time.time()))
        user_id = cur.fetchone()[0]
        conn.execute("INSERT INTO guest_clients (client_key, user_id, created_at) VALUES (?, ?, ?)",
                     (key, user_id, time.time()))
        conn.execute("INSERT OR IGNORE INTO user_profiles (user_id) VALUES (?)", (user_id,))
    return {"id": user_id, "username": "访客"}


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
                "INSERT INTO users (username, password_hash, salt, created_at) VALUES (?, ?, ?, ?) RETURNING id",
                (username, pwd_hash, salt, time.time()),
            )
            user_id = cur.fetchone()[0]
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
