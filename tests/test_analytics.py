"""使用者資料收集：同意等級、回饋、事件白名單、找不到的查詢、刪除、後台權限"""
import uuid

import pytest
from langchain_core.messages import AIMessage, HumanMessage


def _call(name, args):
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": f"call_{uuid.uuid4().hex[:8]}"}])


def _tid():
    return "t" + uuid.uuid4().hex[:10]


def _cid():
    return "c" + uuid.uuid4().hex[:12]


def _h(cid, consent="basic"):
    return {"X-Client-Id": cid, "X-Analytics-Consent": consent}


@pytest.fixture
def admin(monkeypatch):
    monkeypatch.setenv("ANALYTICS_ADMIN_TOKEN", "secret-admin")
    return {"X-Admin-Token": "secret-admin"}


@pytest.fixture
def echo_llm(scripted_llm):
    return scripted_llm(lambda messages: "好的")


def _turn(turn_id):
    from app.core.analytics import _rows
    rows = _rows("SELECT * FROM chat_turns WHERE id = ?", (turn_id,))
    return rows[0] if rows else None


def test_basic_consent_records_metrics_without_text(client, echo_llm):
    cid = _cid()
    r = client.post("/api/chat", json={"message": "我的秘密食譜", "thread_id": _tid()}, headers=_h(cid)).json()
    assert len(r["turn_id"]) == 32 and "signals" not in r
    row = _turn(r["turn_id"])
    assert row["status"] == "ok" and row["consent"] == "basic"
    assert row["msg_chars"] == len("我的秘密食譜") and row["user_text"] is None and row["reply_text"] is None
    assert row["client_hash"] and cid not in row.values()                # 只存雜湊，不存原始 client id


def test_none_consent_records_nothing(client, echo_llm):
    r = client.post("/api/chat", json={"message": "嗨", "thread_id": _tid()}, headers=_h(_cid(), "none")).json()
    assert r["reply"] == "好的" and _turn(r["turn_id"]) is None


def test_full_consent_needs_server_switch(client, echo_llm, monkeypatch):
    monkeypatch.setenv("ANALYTICS_STORE_TEXT", "0")          # 不受本機 .env 影響
    cid = _cid()
    r = client.post("/api/chat", json={"message": "番茄炒蛋", "thread_id": _tid()}, headers=_h(cid, "full")).json()
    assert _turn(r["turn_id"])["user_text"] is None          # 伺服器沒開 → 降為 basic

    monkeypatch.setenv("ANALYTICS_STORE_TEXT", "1")
    r = client.post("/api/chat", json={"message": "番茄炒蛋", "thread_id": _tid()}, headers=_h(cid, "full")).json()
    row = _turn(r["turn_id"])
    assert row["consent"] == "full" and row["user_text"] == "番茄炒蛋" and row["reply_text"] == "好的"


def test_tool_calls_and_misses_are_recorded(client, scripted_llm):
    def policy(messages):
        if isinstance(messages[-1], HumanMessage):
            return _call("find_recipe", {"dish_name": "火星烤恐龍蛋"})
        return "菜譜庫沒有這道"

    scripted_llm(policy)
    r = client.post("/api/chat", json={"message": "我想做火星烤恐龍蛋", "thread_id": _tid()},
                    headers=_h(_cid())).json()
    import json
    row = _turn(r["turn_id"])
    assert [c["name"] for c in json.loads(row["tool_calls_json"])] == ["find_recipe"]
    assert json.loads(row["misses_json"]) == [{"tool": "find_recipe", "query": "火星烤恐龍蛋"}]


def test_chat_error_is_recorded(client, monkeypatch):
    from app.agent import chat as chat_mod
    chat_mod.set_chat_llm(None)
    monkeypatch.delenv("CHAT_API_KEY", raising=False)
    cid = _cid()
    assert client.post("/api/chat", json={"message": "嗨", "thread_id": _tid()}, headers=_h(cid)).status_code == 503
    from app.core.analytics import _rows, client_hash
    rows = _rows("SELECT status, error_type FROM chat_turns WHERE client_hash = ?", (client_hash(cid),))
    assert rows == [{"status": "error", "error_type": "RuntimeError"}]


def test_feedback_flow_and_ownership(client, echo_llm):
    cid = _cid()
    turn = client.post("/api/chat", json={"message": "嗨", "thread_id": _tid()}, headers=_h(cid)).json()["turn_id"]

    r = client.post("/api/feedback", json={"turn_id": turn, "rating": -1, "tags": ["wrong_info", "亂填"],
                                           "comment": "步驟少了一步"}, headers=_h(cid))
    assert r.status_code == 200 and r.json()["tags"] == ["wrong_info"]    # 非白名單標籤被丟掉
    # 改成 👍 會覆蓋
    assert client.post("/api/feedback", json={"turn_id": turn, "rating": 1}, headers=_h(cid)).json()["rating"] == 1
    # 別人不能幫這輪評分
    assert client.post("/api/feedback", json={"turn_id": turn, "rating": -1}, headers=_h(_cid())).status_code == 404
    assert client.post("/api/feedback", json={"turn_id": "x", "rating": 1}, headers=_h(cid)).status_code == 400
    assert client.post("/api/feedback", json={"turn_id": turn, "rating": 5}, headers=_h(cid)).status_code == 400


def test_feedback_comment_keeps_original_text(client, echo_llm):
    cid = _cid()
    turn = client.post("/api/chat", json={"message": "嗨", "thread_id": _tid()}, headers=_h(cid)).json()["turn_id"]
    client.post("/api/feedback", json={"turn_id": turn, "rating": -1, "comment": "馬鈴薯沒煮熟"}, headers=_h(cid))
    from app.core.analytics import _rows
    assert _rows("SELECT comment FROM feedback WHERE turn_id = ?", (turn,))[0]["comment"] == "馬鈴薯沒煮熟"


def test_events_whitelist_and_consent(client):
    cid = _cid()
    assert client.post("/api/events", json={"name": "cook_start", "props": {"recipe_id": "r1", "x": [1]}},
                       headers=_h(cid)).json()["status"] == "ok"
    assert client.post("/api/events", json={"name": "cook_start"}, headers=_h(cid, "none")).json()["status"] == "skipped"
    assert client.post("/api/events", json={"name": "hack"}, headers=_h(cid)).status_code == 400
    from app.core.analytics import _rows, client_hash
    rows = _rows("SELECT props_json FROM events WHERE client_hash = ?", (client_hash(cid),))
    assert rows == [{"props_json": '{"recipe_id": "r1"}'}]                  # 非純量屬性被丟掉


def test_delete_my_data_only_removes_mine(client, echo_llm):
    mine, other = _cid(), _cid()
    for cid in (mine, other):
        t = client.post("/api/chat", json={"message": "嗨", "thread_id": _tid()}, headers=_h(cid)).json()["turn_id"]
        client.post("/api/feedback", json={"turn_id": t, "rating": 1}, headers=_h(cid))
        client.post("/api/events", json={"name": "new_chat"}, headers=_h(cid))
    r = client.request("DELETE", "/api/analytics/me", headers=_h(mine)).json()
    assert r["deleted"] == {"chat_turns": 1, "feedback": 1, "events": 1, "agent_traces": 1}
    from app.core.analytics import _rows, client_hash
    assert _rows("SELECT id FROM chat_turns WHERE client_hash = ?", (client_hash(other),))


def test_admin_endpoints_require_token(client, echo_llm, admin):
    assert client.get("/api/analytics/summary").status_code == 403
    assert client.get("/api/analytics/summary", headers={"X-Admin-Token": "wrong"}).status_code == 403

    cid = _cid()
    turn = client.post("/api/chat", json={"message": "嗨", "thread_id": _tid()}, headers=_h(cid)).json()["turn_id"]
    client.post("/api/feedback", json={"turn_id": turn, "rating": -1, "tags": ["too_slow"]}, headers=_h(cid))
    s = client.get("/api/analytics/summary?days=1", headers=admin).json()
    assert s["turns"]["total"] >= 1 and s["feedback"]["down"] >= 1
    assert s["feedback"]["down_tags"]["too_slow"] >= 1 and s["daily"]

    rows = client.get("/api/analytics/export?kind=feedback", headers=admin).json()["rows"]
    assert any(r["turn_id"] == turn and r["tags"] == ["too_slow"] for r in rows)
    assert client.get("/api/analytics/export?kind=users", headers=admin).status_code == 400


def test_admin_disabled_without_token(client, monkeypatch):
    monkeypatch.setenv("ANALYTICS_ADMIN_TOKEN", "")
    assert client.get("/api/analytics/summary", headers={"X-Admin-Token": ""}).status_code == 403


def test_negative_cases_rebuild_conversation(client, echo_llm, monkeypatch):
    monkeypatch.setenv("ANALYTICS_STORE_TEXT", "1")
    cid, tid = _cid(), _tid()
    client.post("/api/chat", json={"message": "我有雞腿", "thread_id": tid}, headers=_h(cid, "full"))
    turn = client.post("/api/chat", json={"message": "第二道怎麼做", "thread_id": tid},
                       headers=_h(cid, "full")).json()["turn_id"]
    client.post("/api/feedback", json={"turn_id": turn, "rating": -1, "tags": ["misunderstood"]}, headers=_h(cid))
    from app.core.analytics import negative_cases
    case = next(c for c in negative_cases(1) if c["id"] == f"fb-{turn[:8]}")
    assert case["turns"] == ["我有雞腿", "第二道怎麼做"] and case["_feedback"]["tags"] == ["misunderstood"]


def test_analytics_disabled_globally(client, echo_llm, monkeypatch):
    monkeypatch.setenv("ANALYTICS_ENABLED", "0")
    cid = _cid()
    r = client.post("/api/chat", json={"message": "嗨", "thread_id": _tid()}, headers=_h(cid)).json()
    assert _turn(r["turn_id"]) is None
    assert client.post("/api/feedback", json={"turn_id": r["turn_id"], "rating": 1},
                       headers=_h(cid)).json()["status"] == "disabled"
