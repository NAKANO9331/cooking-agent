"""使用者資料收集（用於後續優化）：對話紀錄指標 / 使用者回饋 / 功能使用事件

隱私分級（由使用者在前端選擇，透過 X-Analytics-Consent 標頭帶上；沒帶標頭視為 basic）：
- none ：不收集。只有使用者主動送出的評分（有幫助／沒幫助）會保存
- basic：匿名指標——延遲、用了哪些工具、工具錯誤、卡片類型、是否傳照片、字數、
         「找不到」的查詢（找不到的菜名/知識/代換，用來決定補哪些資料）、功能使用事件
- full ：再加上對話原文（還需伺服器端 ANALYTICS_STORE_TEXT=1 才會真的存）

訪客以瀏覽器產生的匿名 client id 區分（X-Client-Id），入庫前加鹽雜湊，不存原值。
資料保存 ANALYTICS_RETENTION_DAYS 天（預設 90），啟動時自動清除過期資料。
"""
import hashlib
import hmac
import json
import os
import re
import time
from collections import Counter, defaultdict
from datetime import datetime

from app.core.auth import _connect, _lock

CONSENT_LEVELS = ("none", "basic", "full")
DEFAULT_CONSENT = "basic"

# 前端可回報的事件（白名單，避免被灌任意資料）
EVENT_NAMES = frozenset({
    "meal_pick",           # 選了這一餐的時段（早餐／午餐／晚餐／宵夜）
    "meal_quick",          # 按了「用剩下的食材做○○」
    "suggestion_click",    # 點了建議問題
    "voice_input",         # 用了語音輸入
    "tts_play",            # 按了朗讀
    "cook_start",          # 從卡片開始做菜
    "cook_finish",         # 做完扣庫存
    "shopping_list_open",  # 打開購物清單
    "shopping_list_copy",  # 複製購物清單
    "undo",                # 撤銷
    "vision_to_fridge",    # 照片辨識結果放進冰箱
    "barcode_to_fridge",   # 掃條碼的商品放進冰箱
    "new_chat",            # 開新對話
    "followup_click",      # 點了回覆下方的快捷回覆
    "greeting_click",      # 點了開場問候的建議問題
    "regenerate",          # 重新產生回覆
    "edit_message",        # 編輯上一則訊息後重送
    "stop_generation",     # 回覆到一半按停止
    "copy_reply",          # 複製回覆
    "thread_switch",       # 切換到過去的對話
    "thread_rename",       # 對話改名
    "thread_delete",       # 刪除對話
    "choice_click",        # 點了助理給的選項按鈕
    "recipe_pick",         # 從推薦結果選了一道（「就做這道」）
    "recipe_more",         # 推薦結果「換一組」
    "voice_chat_start",    # 開始語音對話模式
    "voice_chat_end",      # 結束語音對話模式（reason：使用者關閉／一直沒聽到／說「結束」）
})

# 👎 的原因標籤
FEEDBACK_TAGS = frozenset({
    "bad_recommendation",  # 推薦不合適
    "wrong_info",          # 步驟或資訊有誤
    "dish_missing",        # 找不到想要的菜
    "misunderstood",       # 沒聽懂我的意思
    "too_slow",            # 回答太慢
    "too_long",            # 太囉嗦
    "other",
})

USER_TABLES = ("chat_turns", "feedback", "events", "agent_traces")   # 刪除本人資料與過期清理的範圍

MAX_TEXT = 2000
MAX_COMMENT = 500
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_TURN_RE = re.compile(r"^[0-9a-f]{32}$")


def enabled() -> bool:
    return os.getenv("ANALYTICS_ENABLED", "1") == "1"


def store_text_allowed() -> bool:
    return os.getenv("ANALYTICS_STORE_TEXT", "0") == "1"


def retention_days() -> int:
    return int(os.getenv("ANALYTICS_RETENTION_DAYS", "90"))


def check_admin(token: str | None) -> bool:
    """後台 API：未設定 ANALYTICS_ADMIN_TOKEN 時一律拒絕"""
    expected = os.getenv("ANALYTICS_ADMIN_TOKEN", "")
    return bool(expected) and hmac.compare_digest((token or "").encode(), expected.encode())


def _hash(value: str) -> str:
    salt = os.getenv("ANALYTICS_SALT") or "cooking-agent"
    return hashlib.sha256(f"{salt}:{value}".encode()).hexdigest()[:16]


def client_hash(client_id: str | None) -> str | None:
    cid = (client_id or "").strip()
    return _hash("c:" + cid) if _ID_RE.match(cid) else None


def effective_consent(consent: str | None) -> str:
    """使用者選擇 × 伺服器設定 → 實際收集等級"""
    if not enabled():
        return "none"
    level = (consent or DEFAULT_CONSENT).strip().lower()
    if level not in CONSENT_LEVELS:
        level = DEFAULT_CONSENT
    if level == "full" and not store_text_allowed():
        level = "basic"
    return level


def new_turn_id() -> str:
    import uuid
    return uuid.uuid4().hex


# ---------- 資料表 ----------

_ready = False


def _ensure_tables() -> None:
    global _ready
    if _ready:
        return
    with _lock, _connect() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS chat_turns (
            id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            client_hash TEXT,
            thread_hash TEXT NOT NULL,
            consent TEXT NOT NULL,
            status TEXT NOT NULL,
            error_type TEXT,
            latency_ms INTEGER NOT NULL,
            has_image INTEGER NOT NULL DEFAULT 0,
            msg_chars INTEGER NOT NULL DEFAULT 0,
            reply_chars INTEGER NOT NULL DEFAULT 0,
            tool_calls_json TEXT NOT NULL DEFAULT '[]',
            tool_errors_json TEXT NOT NULL DEFAULT '[]',
            misses_json TEXT NOT NULL DEFAULT '[]',
            card_types_json TEXT NOT NULL DEFAULT '[]',
            user_text TEXT,
            reply_text TEXT,
            created_at REAL NOT NULL
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_turns_created ON chat_turns(created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_turns_thread ON chat_turns(thread_hash, created_at)")
        conn.execute("""CREATE TABLE IF NOT EXISTS feedback (
            turn_id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            client_hash TEXT,
            rating INTEGER NOT NULL,
            tags_json TEXT NOT NULL DEFAULT '[]',
            comment TEXT DEFAULT '',
            created_at REAL NOT NULL
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            client_hash TEXT,
            name TEXT NOT NULL,
            props_json TEXT NOT NULL DEFAULT '{}',
            created_at REAL NOT NULL
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_created ON events(created_at)")
        # agent 迴圈的運作指標（獨立一張表，不必變更既有的 chat_turns）
        conn.execute("""CREATE TABLE IF NOT EXISTS agent_traces (
            turn_id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            client_hash TEXT,
            llm_calls INTEGER NOT NULL DEFAULT 0,
            tool_calls INTEGER NOT NULL DEFAULT 0,
            input_tokens INTEGER NOT NULL DEFAULT 0,
            output_tokens INTEGER NOT NULL DEFAULT 0,
            revisions INTEGER NOT NULL DEFAULT 0,
            blocked_json TEXT NOT NULL DEFAULT '[]',
            issues_json TEXT NOT NULL DEFAULT '[]',
            policy_version INTEGER NOT NULL DEFAULT 0,
            created_at REAL NOT NULL
        )""")
    _ready = True


# ---------- 從一輪對話萃取訊號 ----------

def turn_signals(turn_msgs: list) -> dict:
    """本輪新增的 LangChain 訊息 → 工具呼叫、工具錯誤、找不到的查詢、卡片類型"""
    from langchain_core.messages import AIMessage, ToolMessage
    calls, by_id = [], {}
    for m in turn_msgs:
        if isinstance(m, AIMessage):
            for tc in m.tool_calls or []:
                calls.append({"name": tc["name"], "args": tc.get("args") or {}})
                by_id[tc.get("id")] = calls[-1]
    errors, misses, cards = [], [], []
    for m in turn_msgs:
        if not isinstance(m, ToolMessage):
            continue
        call = by_id.get(m.tool_call_id) or {"name": m.name or "", "args": {}}
        if m.status == "error":
            errors.append(call["name"])
        if m.artifact and isinstance(m.artifact, dict):
            cards.append(m.artifact.get("type", ""))
        query = _miss_query(call, m.content if isinstance(m.content, str) else "")
        if query:
            misses.append({"tool": call["name"], "query": query[:100]})
    replies = [m for m in turn_msgs if isinstance(m, AIMessage)]
    usage = [m.usage_metadata or {} for m in replies]
    agent = {"llm_calls": len(replies), "tool_calls": len(calls),
             "input_tokens": sum(u.get("input_tokens", 0) for u in usage),
             "output_tokens": sum(u.get("output_tokens", 0) for u in usage),
             "blocked": [m.additional_kwargs["guard"] for m in turn_msgs
                         if isinstance(m, ToolMessage) and m.additional_kwargs.get("guard")]}
    return {"tool_calls": calls, "tool_errors": errors, "misses": misses, "card_types": cards, "agent": agent}


def _miss_query(call: dict, content: str) -> str | None:
    """工具「找不到」的回覆 → 使用者想要但資料庫沒有的東西"""
    name, args = call["name"], call["args"]
    if name == "find_recipe":
        try:
            if json.loads(content).get("found") is False:
                return str(args.get("dish_name", ""))
        except (ValueError, AttributeError):
            pass
    elif name == "recommend_recipes" and content.startswith("菜譜庫找不到"):
        ings = "、".join(str(i.get("name", "")) for i in args.get("ingredients") or [] if isinstance(i, dict))
        return str(args.get("request_text") or ings or "（只用冰箱庫存）")
    elif name == "search_cooking_knowledge" and content.startswith("知識庫沒有"):
        return str(args.get("question", ""))
    elif name == "find_substitute" and content.startswith("代換字典沒有"):
        return str(args.get("ingredient", ""))
    return None


# ---------- 寫入 ----------

def record_turn(turn_id: str, user_id: int, client_id: str | None, thread_id: str, consent: str | None, *,
                latency_ms: int, status: str = "ok", error_type: str | None = None,
                message: str = "", reply: str = "", has_image: bool = False,
                signals: dict | None = None) -> bool:
    """記錄一輪對話；consent=none 時不寫入。回傳是否有寫入"""
    level = effective_consent(consent)
    if level == "none":
        return False
    _ensure_tables()
    s = signals or {}
    full = level == "full"
    with _lock, _connect() as conn:
        conn.execute(
            "INSERT INTO chat_turns (id, user_id, client_hash, thread_hash, consent, status, error_type,"
            " latency_ms, has_image, msg_chars, reply_chars, tool_calls_json, tool_errors_json, misses_json,"
            " card_types_json, user_text, reply_text, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET user_id=excluded.user_id, client_hash=excluded.client_hash, "
            "thread_hash=excluded.thread_hash, consent=excluded.consent, status=excluded.status, "
            "error_type=excluded.error_type, latency_ms=excluded.latency_ms, has_image=excluded.has_image, "
            "msg_chars=excluded.msg_chars, reply_chars=excluded.reply_chars, tool_calls_json=excluded.tool_calls_json, "
            "tool_errors_json=excluded.tool_errors_json, misses_json=excluded.misses_json, "
            "card_types_json=excluded.card_types_json, user_text=excluded.user_text, "
            "reply_text=excluded.reply_text, created_at=excluded.created_at",
            (turn_id, user_id, client_hash(client_id), _hash(f"t:{user_id}:{client_id or ''}:{thread_id}"),
             level, status, error_type, int(latency_ms), int(bool(has_image)), len(message or ""), len(reply or ""),
             json.dumps(s.get("tool_calls", []), ensure_ascii=False),
             json.dumps(s.get("tool_errors", []), ensure_ascii=False),
             json.dumps(s.get("misses", []), ensure_ascii=False),
             json.dumps(s.get("card_types", []), ensure_ascii=False),
             (message or "")[:MAX_TEXT] if full else None,
             (reply or "")[:MAX_TEXT] if full else None,
             time.time()))
        a = s.get("agent")
        if a:
            conn.execute(
                "INSERT INTO agent_traces (turn_id, user_id, client_hash, llm_calls, tool_calls, input_tokens,"
                " output_tokens, revisions, blocked_json, issues_json, policy_version, created_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(turn_id) DO NOTHING",
                (turn_id, user_id, client_hash(client_id), a.get("llm_calls", 0) + a.get("revisions", 0),
                 a.get("tool_calls", 0), a.get("input_tokens", 0), a.get("output_tokens", 0), a.get("revisions", 0),
                 json.dumps(a.get("blocked", [])), json.dumps(a.get("issues", [])),
                 a.get("policy_version", 0), time.time()))
    return True


def record_feedback(user_id: int, client_id: str | None, turn_id: str, rating: int,
                    tags: list[str] | None = None, comment: str = "") -> dict:
    """使用者主動送出的回饋（不受 consent 限制）。同一輪重複送出會覆蓋"""
    if not _TURN_RE.match(turn_id or ""):
        raise ValueError("turn_id 格式錯誤")
    if rating not in (1, -1):
        raise ValueError("rating 只能是 1 或 -1")
    tags = sorted({t for t in (tags or []) if t in FEEDBACK_TAGS})
    _ensure_tables()
    ch = client_hash(client_id)
    with _lock, _connect() as conn:
        row = conn.execute("SELECT user_id, client_hash FROM chat_turns WHERE id = ?", (turn_id,)).fetchone()
        # 有紀錄的那輪只能由本人評分（訪客模式 user_id 都是 0，所以再比對 client）
        if row and (row[0] != user_id or (row[1] and row[1] != ch)):
            raise PermissionError("找不到這則回覆")
        conn.execute(
            "INSERT INTO feedback (turn_id, user_id, client_hash, rating, tags_json, comment, created_at)"
            " VALUES (?,?,?,?,?,?,?) ON CONFLICT(turn_id) DO UPDATE SET user_id=excluded.user_id, "
            "client_hash=excluded.client_hash, rating=excluded.rating, tags_json=excluded.tags_json, "
            "comment=excluded.comment, created_at=excluded.created_at",
            (turn_id, user_id, ch, rating, json.dumps(tags), (comment or "").strip()[:MAX_COMMENT], time.time()))
    return {"turn_id": turn_id, "rating": rating, "tags": tags}


def _clean_props(props: dict | None) -> dict:
    out = {}
    for k, v in list((props or {}).items())[:10]:
        if not isinstance(k, str) or len(k) > 32:
            continue
        if isinstance(v, bool) or isinstance(v, (int, float)):
            out[k] = v
        elif isinstance(v, str):
            out[k] = v[:100]
    return out


def record_event(user_id: int, client_id: str | None, consent: str | None, name: str,
                 props: dict | None = None) -> bool:
    if name not in EVENT_NAMES:
        raise ValueError(f"未知的事件：{name}")
    if effective_consent(consent) == "none":
        return False
    _ensure_tables()
    with _lock, _connect() as conn:
        conn.execute("INSERT INTO events (user_id, client_hash, name, props_json, created_at) VALUES (?,?,?,?,?)",
                     (user_id, client_hash(client_id), name,
                      json.dumps(_clean_props(props), ensure_ascii=False), time.time()))
    return True


def delete_my_data(user_id: int, client_id: str | None) -> dict:
    """刪除本人的所有收集資料：登入使用者以 user_id，訪客以 client id 比對"""
    _ensure_tables()
    ch = client_hash(client_id)
    if user_id:
        where, args = "user_id = ?", (user_id,)
    elif ch:
        where, args = "user_id = 0 AND client_hash = ?", (ch,)
    else:
        return {t: 0 for t in USER_TABLES}
    counts = {}
    with _lock, _connect() as conn:
        for table in USER_TABLES:
            counts[table] = conn.execute(f"DELETE FROM {table} WHERE {where}", args).rowcount
    return counts


def purge_expired() -> int:
    _ensure_tables()
    cutoff = time.time() - retention_days() * 86400
    with _lock, _connect() as conn:
        return sum(conn.execute(f"DELETE FROM {t} WHERE created_at < ?", (cutoff,)).rowcount
                   for t in USER_TABLES)


# ---------- 讀取（後台 / 報表） ----------

def _rows(sql: str, args: tuple = ()) -> list[dict]:
    _ensure_tables()
    with _lock, _connect() as conn:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]


def _local_date(ts: float) -> str:
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Taipei"))
    except Exception:  # noqa: BLE001
        tz = None
    return datetime.fromtimestamp(ts, tz).strftime("%Y-%m-%d")


def _percentile(values: list[int], p: float) -> int | None:
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, int(round(p * (len(s) - 1))))]


def summary(days: int = 30) -> dict:
    since = time.time() - days * 86400
    turns = _rows("SELECT * FROM chat_turns WHERE created_at >= ?", (since,))
    fb = _rows("SELECT * FROM feedback WHERE created_at >= ?", (since,))
    events = _rows("SELECT name, COUNT(*) AS n FROM events WHERE created_at >= ? GROUP BY name ORDER BY n DESC",
                   (since,))

    ok = [t for t in turns if t["status"] == "ok"]
    daily: dict[str, dict] = defaultdict(lambda: {"turns": 0, "clients": set()})
    tools = defaultdict(lambda: {"calls": 0, "errors": 0, "up": 0, "down": 0})
    misses = Counter()
    turn_tools: dict[str, set] = {}
    for t in turns:
        d = daily[_local_date(t["created_at"])]
        d["turns"] += 1
        d["clients"].add(t["client_hash"] or f"u{t['user_id']}")
        names = [c["name"] for c in json.loads(t["tool_calls_json"])]
        turn_tools[t["id"]] = set(names)
        for n in names:
            tools[n]["calls"] += 1
        for n in json.loads(t["tool_errors_json"]):
            tools[n]["errors"] += 1
        for m in json.loads(t["misses_json"]):
            misses[(m["tool"], m["query"])] += 1

    tags = Counter()
    for f in fb:
        for n in turn_tools.get(f["turn_id"], ()):
            tools[n]["up" if f["rating"] > 0 else "down"] += 1
        if f["rating"] < 0:
            tags.update(json.loads(f["tags_json"]))
    up = sum(1 for f in fb if f["rating"] > 0)

    texts = {t["id"]: t for t in turns}
    negatives = [{"turn_id": f["turn_id"], "tags": json.loads(f["tags_json"]), "comment": f["comment"],
                  "user_text": (texts.get(f["turn_id"]) or {}).get("user_text"),
                  "reply_text": (texts.get(f["turn_id"]) or {}).get("reply_text"),
                  "created_at": f["created_at"]}
                 for f in sorted(fb, key=lambda f: -f["created_at"]) if f["rating"] < 0][:20]
    latencies = [t["latency_ms"] for t in ok]
    return {
        "agent": _agent_summary(_rows("SELECT * FROM agent_traces WHERE created_at >= ?", (since,))),
        "participants": _participants(turns, fb, since),
        "days": days,
        "turns": {
            "total": len(turns),
            "unique_clients": len({t["client_hash"] or f"u{t['user_id']}" for t in turns}),
            "error_rate": round(sum(t["status"] == "error" for t in turns) / len(turns), 3) if turns else None,
            "aborted": sum(t["status"] == "aborted" for t in turns),   # 使用者按「停止」
            "latency_ms_p50": _percentile(latencies, 0.5),
            "latency_ms_p95": _percentile(latencies, 0.95),
            "with_image": sum(t["has_image"] for t in turns),
            "no_tool_turns": sum(1 for t in ok if not turn_tools.get(t["id"])),
        },
        "daily": [{"date": k, "turns": v["turns"], "clients": len(v["clients"])} for k, v in sorted(daily.items())],
        "tools": sorted(({"name": k, **v} for k, v in tools.items()), key=lambda x: -x["calls"]),
        "feedback": {
            "total": len(fb), "up": up, "down": len(fb) - up,
            "satisfaction": round(up / len(fb), 3) if fb else None,
            "down_tags": dict(tags.most_common()),
        },
        "top_misses": [{"tool": k[0], "query": k[1], "count": n} for k, n in misses.most_common(30)],
        "events": {e["name"]: e["n"] for e in events},
        "recent_negative": negatives,
    }


def _agent_summary(traces: list[dict]) -> dict:
    """agent 迴圈的健康度：平均步數、token、守門攔截與回覆修正的次數"""
    n = len(traces)

    def avg(key):
        return round(sum(t[key] for t in traces) / n, 2) if n else None
    blocked, issues = Counter(), Counter()
    for t in traces:
        blocked.update(json.loads(t["blocked_json"]))
        issues.update(json.loads(t["issues_json"]))
    return {"turns": n, "avg_llm_calls": avg("llm_calls"), "avg_tool_calls": avg("tool_calls"),
            "avg_input_tokens": avg("input_tokens"), "avg_output_tokens": avg("output_tokens"),
            "revised_turns": sum(t["revisions"] > 0 for t in traces),
            "blocked": dict(blocked), "issues": dict(issues)}


def _participants(turns: list[dict], fb: list[dict], since: float) -> list[dict]:
    """依受測者（個人邀請碼）分組；沒有個人碼的訪客不列入"""
    from app.core.invites import labels_by_user
    labels = labels_by_user()
    if not labels:
        return []
    per: dict[str, dict] = {}

    def row(uid):
        lb = labels.get(uid)
        if lb is None:
            return None
        return per.setdefault(lb, {"label": lb, "turns": 0, "errors": 0, "misses": 0, "up": 0, "down": 0,
                                   "down_tags": Counter(), "comments": [], "events": 0, "last_active": None})

    for t in turns:
        r = row(t["user_id"])
        if r:
            r["turns"] += 1
            r["errors"] += t["status"] == "error"
            r["misses"] += len(json.loads(t["misses_json"]))
            r["last_active"] = max(r["last_active"] or 0, t["created_at"])
    for f in fb:
        r = row(f["user_id"])
        if r:
            r["up" if f["rating"] > 0 else "down"] += 1
            if f["rating"] < 0:
                r["down_tags"].update(json.loads(f["tags_json"]))
                if f["comment"]:
                    r["comments"].append(f["comment"])
    for e in _rows("SELECT user_id, COUNT(*) AS n, MAX(created_at) AS last FROM events WHERE created_at >= ? GROUP BY user_id",
                   (since,)):
        r = row(e["user_id"])
        if r:
            r["events"] += e["n"]
            r["last_active"] = max(r["last_active"] or 0, e["last"])
    out = []
    for r in sorted(per.values(), key=lambda x: x["label"]):
        rated = r["up"] + r["down"]
        out.append({**r, "down_tags": dict(r["down_tags"]), "satisfaction": round(r["up"] / rated, 3) if rated else None})
    return out


def export(kind: str, days: int = 30) -> list[dict]:
    """原始資料匯出（JSON 欄位會展開）；client_hash 已是雜湊，不含可識別資訊"""
    table = {"turns": "chat_turns", "feedback": "feedback", "events": "events",
             "agent": "agent_traces"}.get(kind)
    if table is None:
        raise ValueError("kind 只能是 turns / feedback / events / agent")
    rows = _rows(f"SELECT * FROM {table} WHERE created_at >= ? ORDER BY created_at", (time.time() - days * 86400,))
    from app.core.invites import labels_by_user
    labels = labels_by_user()
    for r in rows:
        r["participant"] = labels.get(r.get("user_id"))
        for k in [k for k in r if k.endswith("_json")]:
            r[k[:-5]] = json.loads(r.pop(k) or "null")
    return rows


def negative_cases(days: int = 30) -> list[dict]:
    """負評且有原文的對話 → tests/eval/cases.jsonl 格式的候選案例（expect 需人工補上）"""
    rows = _rows(
        "SELECT f.turn_id, f.tags_json, f.comment, f.user_id, t.thread_hash, t.created_at, t.reply_text "
        "FROM feedback f JOIN chat_turns t ON t.id = f.turn_id "
        "WHERE f.rating < 0 AND t.user_text IS NOT NULL AND f.created_at >= ? ORDER BY f.created_at",
        (time.time() - days * 86400,))
    from app.core.invites import labels_by_user
    labels = labels_by_user()
    cases = []
    for r in rows:
        # 同一段對話在這一輪之前（含）的使用者訊息，重現多輪情境
        history = _rows("SELECT user_text FROM chat_turns WHERE thread_hash = ? AND created_at <= ? "
                        "AND user_text IS NOT NULL ORDER BY created_at", (r["thread_hash"], r["created_at"]))
        cases.append({
            "id": f"fb-{r['turn_id'][:8]}", "category": "使用者回饋",
            "turns": [h["user_text"] for h in history][-6:], "expect": {},
            "_feedback": {"tags": json.loads(r["tags_json"]), "comment": r["comment"], "reply": r["reply_text"],
                          "participant": labels.get(r["user_id"])},
        })
    return cases
