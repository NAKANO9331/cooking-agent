"""公開分享（用户测试）时的存取控制：邀请码 + 流量限制 + 身分

AccessMiddleware 在所有中介层的最外层：
- 邀请码：有「个人邀请码」（invites 表，scripts/ops/invites.py 管理）或设定了共用的 ACCESS_CODE 时，
  /api/*（/api/health、/api/access 除外）都要带 X-Access-Code；同一个 IP 猜错太多次会被暂时挡下
- 身分：带个人邀请码 → 该受测者的帐号（换手机、换浏览器都是同一个，冰箱跟着走）；
  带共用码或没设邀请码 → 依装置的 X-Client-Id 给访客帐号
- 流量限制：对话/推荐（会呼叫 LLM）与照片辨识按「受测者（或装置）」与「IP」各自限制每分钟、每天的次数，
  另有全站每日上限，避免 API 额度被用光；超过回 429
- 访客身分：把 X-Client-Id 放进 contextvar，免登入模式下 require_user 依此给每台装置独立的帐号
  （冰箱、偏好、对话各自分开）

经过 Cloudflare Tunnel 时，uvicorn 看到的来源都是 127.0.0.1，所以只在来源是本机时采信 CF-Connecting-IP。
限流计数存在记忆体中（单一行程），重启后归零。
"""
import contextvars
import hmac
import json
import os
import re
import time
from collections import defaultdict, deque

current_client_id: contextvars.ContextVar[str | None] = contextvars.ContextVar("current_client_id", default=None)
current_invite_user: contextvars.ContextVar[dict | None] = contextvars.ContextVar("current_invite_user", default=None)

_CLIENT_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_LOOPBACK = {"127.0.0.1", "::1", "localhost"}

# 哪些请求要计入哪个额度：(method, path) → bucket
_BUCKETS = {
    ("POST", "/api/chat"): "llm",
    ("POST", "/api/chat/stream"): "llm",
    ("POST", "/api/recommend"): "llm",
    ("POST", "/api/vision/ingredients"): "vision",
    ("POST", "/api/barcode/lookup"): "barcode",
}
_DEFAULTS = {
    "llm": {"per_min": 8, "per_day": 200, "global_per_day": 3000},
    "vision": {"per_min": 4, "per_day": 40, "global_per_day": 500},
    "barcode": {"per_min": 30, "per_day": 300, "global_per_day": 5000},   # 查 Open Food Facts（免费，但别灌爆）
}


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "") or default)
    except ValueError:
        return default


def access_code() -> str:
    """共用邀请码（选用）"""
    return os.getenv("ACCESS_CODE", "").strip()


def normalize_code(code: str | None) -> str:
    return (code or "").strip().upper()


# ---------- 个人邀请码 ----------

_count_cache = (0.0, 0)
_last_touch: dict[str, float] = {}


def invite_count() -> int:
    """建立过的个人邀请码数量（含已停用；快取 5 秒，避免每个请求都查）

    算「建立过」而不是「有效」的：全部停用时网站应该锁起来，而不是变成谁都能进。
    """
    global _count_cache
    if time.time() - _count_cache[0] > 5:
        from app.core.auth import _connect, _lock
        with _lock, _connect() as conn:
            n = conn.execute("SELECT COUNT(*) FROM invites").fetchone()[0]
        _count_cache = (time.time(), n)
    return _count_cache[1]


def invalidate_invite_cache() -> None:
    global _count_cache
    _count_cache = (0.0, 0)


def lookup_invite(code: str | None) -> dict | None:
    code = normalize_code(code)
    if not code or len(code) > 32:
        return None
    from app.core.auth import _connect, _lock
    with _lock, _connect() as conn:
        row = conn.execute("SELECT code, label, user_id FROM invites WHERE code = ? AND revoked_at IS NULL",
                           (code,)).fetchone()
    return dict(row) if row else None


def invite_account(inv: dict) -> dict:
    """个人邀请码 → 受测者帐号（第一次使用时建立）；顺便记录使用时间"""
    from app.core.auth import _connect, _lock
    now = time.time()
    uid = inv["user_id"]
    with _lock, _connect() as conn:
        if uid is None:
            username = f"invite-{inv['label']}"
            row = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
            if row:
                uid = row[0]
            else:
                uid = conn.execute("INSERT INTO users (username, password_hash, salt, created_at) VALUES (?, ?, ?, ?) RETURNING id",
                                   (username, "!", "", now)).fetchone()[0]
                conn.execute("INSERT OR IGNORE INTO user_profiles (user_id) VALUES (?)", (uid,))
            conn.execute("UPDATE invites SET user_id = ?, first_used_at = COALESCE(first_used_at, ?) WHERE code = ?",
                         (uid, now, inv["code"]))
        if now - _last_touch.get(inv["code"], 0) > 60:   # 最后使用时间每分钟最多写一次
            conn.execute("UPDATE invites SET last_used_at = ? WHERE code = ?", (now, inv["code"]))
            _last_touch[inv["code"]] = now
    return {"id": uid, "username": inv["label"], "label": inv["label"]}


def access_required() -> bool:
    return bool(access_code()) or invite_count() > 0


def check_code(code: str | None) -> bool:
    """这组码能不能进来：不需要邀请码、符合共用码、或是有效的个人邀请码"""
    if not access_required():
        return True
    expected = access_code()
    if expected and hmac.compare_digest(normalize_code(code).encode(), expected.upper().encode()):
        return True
    return lookup_invite(code) is not None


def valid_client_id(cid: str | None) -> str | None:
    cid = (cid or "").strip()
    return cid if _CLIENT_RE.match(cid) else None


class _Limiter:
    def __init__(self):
        self.reset()

    def reset(self):
        self.minute: dict[str, deque] = defaultdict(deque)
        self.day: dict[tuple, int] = defaultdict(int)
        self.failures: dict[str, deque] = defaultdict(deque)

    @staticmethod
    def _today() -> str:
        return time.strftime("%Y-%m-%d")

    def _window(self, key: str, now: float, seconds: int = 60) -> deque:
        q = self.minute[key]
        while q and now - q[0] > seconds:
            q.popleft()
        return q

    def hit(self, bucket: str, keys: list[str]) -> str | None:
        """检查并记录一次；超过任何一个额度就回传给使用者的说明"""
        now, today = time.time(), self._today()
        d = _DEFAULTS[bucket]
        per_min = _env_int(f"RATE_{bucket.upper()}_PER_MIN", d["per_min"])
        per_day = _env_int(f"RATE_{bucket.upper()}_PER_DAY", d["per_day"])
        global_day = _env_int(f"RATE_{bucket.upper()}_GLOBAL_PER_DAY", d["global_per_day"])
        if self.day[(today, bucket, "*")] >= global_day:
            return "今天的試用額度已經用完了，明天再來試試，謝謝你的參與！"
        for k in keys:
            # IP 的每分钟额度放宽 4 倍（同一个 Wi-Fi 下可能有好几个人）
            limit = per_min * 4 if k.startswith("ip:") else per_min
            if len(self._window(f"{bucket}:{k}", now)) >= limit:
                return "傳得有點快，請等一分鐘再試。"
            if not k.startswith("ip:") and self.day[(today, bucket, k)] >= per_day:
                return "你今天的試用次數已經用完了，明天再來試試，謝謝你的參與！"
        for k in keys:
            self.minute[f"{bucket}:{k}"].append(now)
            self.day[(today, bucket, k)] += 1
        self.day[(today, bucket, "*")] += 1
        return None

    def code_blocked(self, ip: str) -> bool:
        return len(self._window(f"fail:{ip}", time.time(), 600)) >= 10

    def code_failed(self, ip: str):
        self.minute[f"fail:{ip}"].append(time.time())


limiter = _Limiter()


def client_ip(scope) -> str:
    host = (scope.get("client") or ("", 0))[0] or ""
    if host in _LOOPBACK:
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        forwarded = headers.get("cf-connecting-ip") or headers.get("x-forwarded-for", "").split(",")[0].strip()
        if forwarded:
            return forwarded
    return host or "unknown"


async def _send_json(send, status: int, body: dict, extra_headers: list | None = None):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    headers = [(b"content-type", b"application/json; charset=utf-8"), (b"content-length", str(len(data)).encode())]
    await send({"type": "http.response.start", "status": status, "headers": headers + (extra_headers or [])})
    await send({"type": "http.response.body", "body": data})


class AccessMiddleware:
    """邀请码、限流、访客身分（纯 ASGI，contextvar 能一路传到同步端点的执行绪）"""

    EXEMPT = ("/api/health", "/api/access")

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api"):
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        ip = client_ip(scope)
        cid = valid_client_id(headers.get("x-client-id"))
        code = headers.get("x-access-code")
        invite = lookup_invite(code) if code else None

        if access_required() and not scope["path"].startswith(self.EXEMPT):
            if limiter.code_blocked(ip):
                return await _send_json(send, 429, {"detail": "嘗試太多次，請 10 分鐘後再試", "code": "access_blocked"})
            if not invite and not check_code(code):
                if code:
                    limiter.code_failed(ip)
                return await _send_json(send, 401, {"detail": "需要邀請碼才能使用", "code": "access_required"})

        user = invite_account(invite) if invite else None
        bucket = _BUCKETS.get((scope["method"], scope["path"]))
        if bucket:
            who = f"u:{user['id']}" if user else (f"c:{cid}" if cid else None)   # 有個人碼就按受測者算
            msg = limiter.hit(bucket, [f"ip:{ip}"] + ([who] if who else []))
            if msg:
                return await _send_json(send, 429, {"detail": msg, "code": "rate_limited"}, [(b"retry-after", b"60")])

        t1 = current_client_id.set(cid)
        t2 = current_invite_user.set(user)
        try:
            await self.app(scope, receive, send)
        finally:
            current_invite_user.reset(t2)
            current_client_id.reset(t1)
