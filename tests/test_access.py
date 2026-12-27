"""公開分享時的存取控制：每台裝置獨立的訪客帳號、邀請碼、流量限制"""
import uuid

import pytest


def _cid():
    return "c" + uuid.uuid4().hex[:16]


@pytest.fixture(autouse=True)
def _reset_limits(monkeypatch):
    from app.core.access import limiter
    limiter.reset()
    monkeypatch.setenv("ACCESS_CODE", "")   # 設成空字串而不是刪掉：刪掉的話延遲 import 時 load_dotenv 會把 .env 的值讀回來
    yield
    limiter.reset()


def test_each_device_has_its_own_fridge(client):
    a, b = {"X-Client-Id": _cid()}, {"X-Client-Id": _cid()}
    client.post("/api/fridge/items", json={"name": "番茄", "amount": "2", "unit": "顆"}, headers=a)
    assert [i["name"] for i in client.get("/api/fridge", headers=a).json()["items"]] == ["番茄"]
    assert client.get("/api/fridge", headers=b).json()["items"] == []


def test_same_device_keeps_its_account(client):
    h = {"X-Client-Id": _cid()}
    client.put("/api/profile", json={"restrictions": ["花生"]}, headers=h)
    assert client.get("/api/profile", headers=h).json()["restrictions"] == ["花生"]
    assert "花生" not in client.get("/api/profile", headers={"X-Client-Id": _cid()}).json()["restrictions"]


def test_invalid_client_id_falls_back_to_shared_guest(client):
    from app.core.auth import ANONYMOUS_USER
    from app.main import require_user
    from app.core.access import current_client_id
    token = current_client_id.set(None)
    try:
        assert require_user(None) == ANONYMOUS_USER
    finally:
        current_client_id.reset(token)
    assert client.get("/api/fridge", headers={"X-Client-Id": "../x"}).status_code == 200


def test_guest_accounts_cannot_log_in(client):
    h = {"X-Client-Id": _cid()}
    client.get("/api/fridge", headers=h)
    from app.core.auth import _connect
    with _connect() as conn:
        name = conn.execute("SELECT username FROM users WHERE username LIKE 'guest-%' ORDER BY id DESC").fetchone()[0]
    assert client.post("/api/auth/login", json={"username": name, "password": "!"}).json()["ok"] is False


def test_access_code_required_when_set(client, monkeypatch):
    monkeypatch.setenv("ACCESS_CODE", "ABC123")
    assert client.get("/api/fridge").status_code == 401
    assert client.get("/api/fridge").json()["code"] == "access_required"
    assert client.get("/api/fridge", headers={"X-Access-Code": "abc123"}).status_code == 200   # 不分大小寫
    assert client.get("/api/health").status_code == 200                                      # 健康檢查不用碼
    assert client.get("/").status_code == 200                                                # 頁面本身不用碼
    assert client.get("/api/access").json() == {"required": True, "ok": False, "label": None}
    assert client.get("/api/access", headers={"X-Access-Code": "ABC123"}).json() == {"required": True, "ok": True, "label": None}
    assert client.post("/api/access", json={"code": "abc123"}).json() == {"ok": True, "label": None}


def test_no_access_code_means_open(client):
    assert client.get("/api/access").json() == {"required": False, "ok": True, "label": None}
    assert client.get("/api/fridge").status_code == 200


def test_wrong_code_attempts_get_blocked(client, monkeypatch):
    monkeypatch.setenv("ACCESS_CODE", "ABC123")
    for _ in range(10):
        assert client.post("/api/access", json={"code": "WRONG"}).json() == {"ok": False, "label": None}
    assert client.post("/api/access", json={"code": "ABC123"}).status_code == 429
    assert client.get("/api/fridge", headers={"X-Access-Code": "ABC123"}).status_code == 429


def test_chat_rate_limit_per_device(client, scripted_llm, monkeypatch):
    monkeypatch.setenv("RATE_LLM_PER_MIN", "2")
    scripted_llm(lambda messages: "好")
    h = {"X-Client-Id": _cid()}
    codes = [client.post("/api/chat", json={"message": "嗨", "thread_id": "t1"}, headers=h).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    r = client.post("/api/chat", json={"message": "嗨", "thread_id": "t1"}, headers=h)
    assert r.json()["code"] == "rate_limited" and r.headers["retry-after"] == "60"
    # 另一台裝置不受影響（同一個 IP 的額度放寬 4 倍）
    assert client.post("/api/chat", json={"message": "嗨", "thread_id": "t1"}, headers={"X-Client-Id": _cid()}).status_code == 200


def test_daily_and_global_limits(client, scripted_llm, monkeypatch):
    scripted_llm(lambda messages: "好")
    monkeypatch.setenv("RATE_LLM_PER_DAY", "1")
    h = {"X-Client-Id": _cid()}
    assert client.post("/api/chat", json={"message": "嗨", "thread_id": "t1"}, headers=h).status_code == 200
    assert "今天" in client.post("/api/chat", json={"message": "嗨", "thread_id": "t1"}, headers=h).json()["detail"]
    monkeypatch.setenv("RATE_LLM_PER_DAY", "100")
    monkeypatch.setenv("RATE_LLM_GLOBAL_PER_DAY", "1")   # 被擋下的那次不計入全站次數
    assert client.post("/api/chat", json={"message": "嗨", "thread_id": "t1"}, headers={"X-Client-Id": _cid()}).status_code == 429


def test_cloudflare_ip_trusted_only_from_loopback():
    from app.core.access import client_ip
    cf = [(b"cf-connecting-ip", b"203.0.113.9")]
    assert client_ip({"client": ("127.0.0.1", 5000), "headers": cf}) == "203.0.113.9"
    assert client_ip({"client": ("198.51.100.7", 5000), "headers": cf}) == "198.51.100.7"   # 外部偽造的不採信


# ---------- 個人邀請碼 ----------

@pytest.fixture
def invites():
    from app.core import invites as inv
    from app.core.auth import _connect
    yield inv
    with _connect() as conn:
        conn.execute("DELETE FROM invites")
        conn.execute("DELETE FROM users WHERE username LIKE 'invite-%'")   # 下個測試重建 P01 時是全新的帳號
    from app.core.access import invalidate_invite_cache
    invalidate_invite_cache()


def test_personal_codes_required_and_labelled(client, invites):
    p1, p2 = invites.create(2, prefix="P")
    assert client.get("/api/fridge").status_code == 401                       # 有個人碼後就需要碼
    assert client.post("/api/access", json={"code": p1["code"].lower()}).json() == {"ok": True, "label": p1["label"]}
    assert client.get("/api/access", headers={"X-Access-Code": p2["code"]}).json()["label"] == p2["label"]
    assert client.get("/api/fridge", headers={"X-Access-Code": p1["code"]}).status_code == 200


def test_same_code_follows_person_across_devices(client, invites):
    p1, p2 = invites.create(2)
    phone = {"X-Access-Code": p1["code"], "X-Client-Id": _cid()}
    laptop = {"X-Access-Code": p1["code"], "X-Client-Id": _cid()}
    other = {"X-Access-Code": p2["code"], "X-Client-Id": _cid()}
    client.post("/api/fridge/items", json={"name": "番茄", "amount": "2", "unit": "顆"}, headers=phone)
    assert [i["name"] for i in client.get("/api/fridge", headers=laptop).json()["items"]] == ["番茄"]   # 換裝置還在
    assert client.get("/api/fridge", headers=other).json()["items"] == []                             # 別人看不到
    listed = {r["label"]: r for r in invites.list_all()}
    assert listed[p1["label"]]["first_used_at"] and not listed[p2["label"]]["first_used_at"] is None


def test_revoked_code_stops_working(client, invites):
    (p1,) = invites.create(1)
    h = {"X-Access-Code": p1["code"]}
    assert client.get("/api/fridge", headers=h).status_code == 200
    assert invites.set_revoked(p1["label"], True)
    assert client.get("/api/fridge", headers=h).status_code == 401
    assert client.get("/api/fridge").status_code == 401        # 全部停用 → 網站鎖住，不是變成開放
    assert invites.set_revoked(p1["label"], False)
    assert client.get("/api/fridge", headers=h).status_code == 200


def test_quota_is_per_person_not_per_device(client, invites, scripted_llm, monkeypatch):
    monkeypatch.setenv("RATE_LLM_PER_MIN", "2")
    scripted_llm(lambda messages: "好")
    (p1,) = invites.create(1)
    devices = [{"X-Access-Code": p1["code"], "X-Client-Id": _cid()} for _ in range(3)]
    codes = [client.post("/api/chat", json={"message": "嗨", "thread_id": "t1"}, headers=h).status_code for h in devices]
    assert codes == [200, 200, 429]                      # 換裝置不會多拿額度


def test_shared_code_still_works_with_personal_codes(client, invites, monkeypatch):
    invites.create(1)
    monkeypatch.setenv("ACCESS_CODE", "TEAM88")
    h = {"X-Access-Code": "team88", "X-Client-Id": _cid()}
    assert client.get("/api/fridge", headers=h).status_code == 200          # 共用碼 → 依裝置的訪客帳號


def test_report_groups_by_participant(client, invites, scripted_llm):
    scripted_llm(lambda messages: "好")
    p1, p2 = invites.create(2)
    h1 = {"X-Access-Code": p1["code"], "X-Client-Id": _cid()}
    turn = client.post("/api/chat", json={"message": "嗨", "thread_id": "t1"}, headers=h1).json()["turn_id"]
    client.post("/api/feedback", json={"turn_id": turn, "rating": -1, "tags": ["too_slow"], "comment": "有點慢"}, headers=h1)
    client.post("/api/events", json={"name": "cook_start"}, headers=h1)
    from app.core.analytics import export, summary
    parts = {p["label"]: p for p in summary(1)["participants"]}
    assert parts[p1["label"]]["turns"] == 1 and parts[p1["label"]]["down"] == 1
    assert parts[p1["label"]]["down_tags"] == {"too_slow": 1} and parts[p1["label"]]["comments"] == ["有點慢"]
    assert parts[p1["label"]]["events"] == 1 and p2["label"] not in parts
    assert any(r["participant"] == p1["label"] for r in export("feedback", 1))
