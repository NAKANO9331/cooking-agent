"""对话机器人互动功能：串流回覆、对话列表、快捷回覆、主动问候、重新产生/编辑、停止后接续"""
import json
import time
import uuid

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage


def _tid():
    return "t" + uuid.uuid4().hex[:10]


def _call(name, args):
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": f"call_{uuid.uuid4().hex[:8]}"}])


def _events(resp):
    """SSE 文字 → [(event, data)]"""
    out = []
    for block in resp.text.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.split("\n") if ": " in line)
        out.append((lines["event"], json.loads(lines["data"])))
    return out


def _guest(client):
    """独立的访客身分（每台装置一个帐号），避免测试之间共用冰箱、对话列表"""
    return {"X-Client-Id": "c" + uuid.uuid4().hex}


# ---------- 串流 ----------

def test_stream_status_delta_done(client, scripted_llm):
    def policy(messages):
        last = messages[-1]
        if isinstance(last, HumanMessage):
            return _call("recommend_recipes", {"ingredients": [
                {"name": "番茄", "amount": "2", "unit": "顆"}, {"name": "雞蛋", "amount": "3", "unit": "顆"}],
                "use_fridge": False})
        return "推薦你西红柿炒蛋"   # 简体用语：串流也要转台湾用语

    scripted_llm(policy)
    h, tid = _guest(client), _tid()
    r = client.post("/api/chat/stream", json={"message": "我有番茄和雞蛋", "thread_id": tid}, headers=h)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    ev = _events(r)
    names = [e for e, _ in ev]
    assert names[0] == "status" and ev[0][1]["label"] == "幫你挑菜中…"
    assert "delta" in names and names[-1] == "done"
    streamed = "".join(d["text"] for e, d in ev if e == "delta")
    assert "番茄" in streamed and "西红柿" not in streamed
    done = ev[-1][1]
    assert done["reply"] == "推薦你番茄炒蛋"
    assert done["cards"][0]["type"] == "recipes" and done["tools_used"] == ["recommend_recipes"]
    assert "有更快就能做好的嗎？" in done["suggestions"]
    assert done["turn_id"] and done["thread"]["title"] == "我有番茄和雞蛋" and "signals" not in done
    # 串流的这一轮也存进记忆
    hist = client.get(f"/api/chat/{tid}", headers=h).json()["messages"]
    assert [m["role"] for m in hist] == ["user", "assistant"]
    assert hist[-1]["suggestions"] == done["suggestions"]


def test_stream_mutes_model_mentions(client, scripted_llm):
    scripted_llm(lambda messages: "我是 DeepSeek 開發的模型")
    r = client.post("/api/chat/stream", json={"message": "你是什麼模型", "thread_id": _tid()}, headers=_guest(client))
    ev = _events(r)
    assert not any("DeepSeek" in d.get("text", "") for e, d in ev if e == "delta")
    assert ev[-1][0] == "done" and "冰箱清庫存的料理助理" in ev[-1][1]["reply"]


def test_stream_rejects_empty_message(client, scripted_llm):
    scripted_llm(lambda messages: "嗨")
    r = client.post("/api/chat/stream", json={"message": "  ", "thread_id": _tid()})
    assert r.status_code == 400


def test_stream_error_event(client, scripted_llm):
    def boom(messages):
        raise RuntimeError("upstream down: api.example.com")

    scripted_llm(boom)
    ev = _events(client.post("/api/chat/stream", json={"message": "嗨", "thread_id": _tid()}, headers=_guest(client)))
    assert ev[-1][0] == "error" and "example.com" not in ev[-1][1]["message"]


# ---------- 对话列表 ----------

def test_thread_list_title_rename_delete(client, scripted_llm):
    scripted_llm(lambda messages: "好")
    h, other = _guest(client), _guest(client)
    a, b = _tid(), _tid()
    client.post("/api/chat", json={"message": "今晚想吃清淡一點的晚餐，有推薦嗎？\n第二行", "thread_id": a}, headers=h)
    time.sleep(0.01)
    r = client.post("/api/chat", json={"message": "苦瓜怎麼處理", "thread_id": b}, headers=h).json()
    assert r["thread"] == {"thread_id": b, "title": "苦瓜怎麼處理", "created": True}

    threads = client.get("/api/chats", headers=h).json()["threads"]
    assert [t["thread_id"] for t in threads] == [b, a]           # 最近的在前
    assert threads[1]["title"] == "今晚想吃清淡一點的晚餐，有推薦嗎"   # 只取第一行、去掉结尾标点
    assert client.get("/api/chats", headers=other).json()["threads"] == []   # 别的使用者看不到

    # 旧对话有新讯息 → 排到最前面，标题不变
    client.post("/api/chat", json={"message": "再一題", "thread_id": a}, headers=h)
    threads = client.get("/api/chats", headers=h).json()["threads"]
    assert threads[0]["thread_id"] == a and threads[0]["title"].startswith("今晚想吃")

    assert client.patch(f"/api/chats/{a}", json={"title": "  晚餐  計畫 "}, headers=h).status_code == 200
    assert client.get("/api/chats", headers=h).json()["threads"][0]["title"] == "晚餐 計畫"
    assert client.patch(f"/api/chats/{a}", json={"title": " "}, headers=h).status_code == 400
    assert client.patch(f"/api/chats/{a}", json={"title": "偷改"}, headers=other).status_code == 404

    client.delete(f"/api/chat/{a}", headers=h)
    assert [t["thread_id"] for t in client.get("/api/chats", headers=h).json()["threads"]] == [b]


def test_auto_title_rules():
    from app.agent.chat_threads import auto_title
    assert auto_title("[照片辨識] 番茄2個、雞蛋3顆、高麗菜1顆、豆腐1盒\n這是照片") == "照片：番茄、雞蛋、高麗菜"
    assert auto_title("[照片辨識] 失敗，請稍後再試") == "照片辨識"
    assert auto_title("   ") == "新對話"
    long = auto_title("我想要做一道很適合夏天吃又不會太油膩的家常菜給全家人")
    assert len(long) == 20 and long.endswith("…")


def test_old_thread_backfilled_on_load(client, scripted_llm):
    """改版前的对话（只有记忆、没有目录）打开时补进对话列表"""
    from app.agent.chat import get_graph, _config
    h, tid = _guest(client), _tid()
    uid = client.get("/api/auth/me", headers=h).json()["user_id"]
    get_graph().update_state(_config(uid, tid), {"messages": [HumanMessage("舊的對話"), AIMessage("好")]},
                             as_node="agent")
    assert client.get("/api/chats", headers=h).json()["threads"] == []
    client.get(f"/api/chat/{tid}", headers=h)
    assert client.get("/api/chats", headers=h).json()["threads"][0]["title"] == "舊的對話"


# ---------- 重新产生 / 编辑 ----------

def test_rewind_then_regenerate_and_edit(client, scripted_llm):
    n = {"i": 0}

    def policy(messages):
        n["i"] += 1
        return f"回覆{n['i']}：{messages[-1].content}"

    scripted_llm(policy)
    h, tid = _guest(client), _tid()
    client.post("/api/chat", json={"message": "第一句", "thread_id": tid}, headers=h)
    client.post("/api/chat", json={"message": "第二句", "thread_id": tid}, headers=h)

    # 重新产生：撤回最后一轮、用原文再送
    r = client.post(f"/api/chat/{tid}/rewind", headers=h).json()
    assert r["message"] == "第二句"
    hist = client.get(f"/api/chat/{tid}", headers=h).json()["messages"]
    assert [m["content"] for m in hist] == ["第一句", "回覆1：第一句"]
    client.post("/api/chat", json={"message": r["message"], "thread_id": tid}, headers=h)
    hist = client.get(f"/api/chat/{tid}", headers=h).json()["messages"]
    assert [m["content"] for m in hist][-2:] == ["第二句", "回覆3：第二句"]

    # 编辑：撤回后送改过的文字
    client.post(f"/api/chat/{tid}/rewind", headers=h)
    client.post("/api/chat", json={"message": "改過的第二句", "thread_id": tid}, headers=h)
    hist = client.get(f"/api/chat/{tid}", headers=h).json()["messages"]
    assert [m["content"] for m in hist] == ["第一句", "回覆1：第一句", "改過的第二句", "回覆4：改過的第二句"]


def test_rewind_expect_guards_previous_turn(client, scripted_llm):
    """「重试」一则没送到后端的讯息（例如被限流）时，不能把上一轮删掉"""
    scripted_llm(lambda messages: "好")
    h, tid = _guest(client), _tid()
    client.post("/api/chat", json={"message": "西红柿怎么挑", "thread_id": tid}, headers=h)
    r = client.post(f"/api/chat/{tid}/rewind", json={"expect": "沒送到的訊息"}, headers=h)
    assert r.status_code == 409
    assert len(client.get(f"/api/chat/{tid}", headers=h).json()["messages"]) == 2
    # 画面上的文字是台湾用语（经过 API 边界转换），也要对得上
    r = client.post(f"/api/chat/{tid}/rewind", json={"expect": "番茄怎麼挑"}, headers=h)
    assert r.status_code == 200
    assert client.get(f"/api/chat/{tid}", headers=h).json()["messages"] == []


def test_rewind_empty_thread_404(client, scripted_llm):
    assert client.post(f"/api/chat/{_tid()}/rewind", headers=_guest(client)).status_code == 404


def test_rewind_keeps_other_users_thread(client, scripted_llm):
    scripted_llm(lambda messages: "好")
    a, b, tid = _guest(client), _guest(client), _tid()
    client.post("/api/chat", json={"message": "我的對話", "thread_id": tid}, headers=a)
    assert client.post(f"/api/chat/{tid}/rewind", headers=b).status_code == 404
    assert len(client.get(f"/api/chat/{tid}", headers=a).json()["messages"]) == 2


# ---------- 停止后接续 ----------

def test_dangling_tool_calls_repaired():
    from app.agent.chat import _repair_dangling_tool_calls
    call = _call("view_fridge", {})
    msgs = [HumanMessage("看冰箱"), call, HumanMessage("算了")]
    out = _repair_dangling_tool_calls(msgs)
    assert [type(m).__name__ for m in out] == ["HumanMessage", "AIMessage", "ToolMessage", "HumanMessage"]
    assert out[2].tool_call_id == call.tool_calls[0]["id"]
    done = [HumanMessage("看冰箱"), call, ToolMessage("空的", tool_call_id=call.tool_calls[0]["id"])]
    assert _repair_dangling_tool_calls(done) == done


def _run_stream(user_id, tid, message, cancel, stop_on=None):
    """用 start_stream 跑一轮（跟串流端点一样在背景执行绪），回传事件；stop_on(event) 为真时模拟使用者按停止"""
    import threading

    from app.agent.chat import _DONE, start_stream
    events, finished = [], threading.Event()

    def emit(event, data):
        if event is _DONE:
            finished.set()
            return
        events.append((event, data))
        if stop_on and stop_on(event):
            cancel.set()

    start_stream(user_id, tid, message, None, None, emit, cancel=cancel)
    assert finished.wait(10)
    return events


def test_stop_while_model_decides_skips_tools(client, scripted_llm):
    """模型决定呼叫工具的同时使用者按了停止：工具不执行（冰箱不会被改），之后还能继续聊"""
    import threading

    from app.agent import chat as chat_mod
    from app.kitchen.fridge import get_fridge
    cancel = threading.Event()

    def policy(messages):
        last = messages[-1]
        if isinstance(last, HumanMessage) and "買了" in last.content:
            cancel.set()   # 模型还在想的时候按了停止
            return _call("update_fridge", {"add": [{"name": "豆腐", "amount": "1", "unit": "盒"}]})
        return "好的"

    llm = scripted_llm(policy)
    tid = _tid()
    events = _run_stream(7, tid, "我買了豆腐", cancel)
    assert not any(i["name"] == "豆腐" for i in get_fridge(7))
    assert events[-1][0] == "done" and events[-1][1]["tools_used"] == ["update_fridge"]
    assert not events[-1][1]["cards"]   # 工具没跑，没有卡片

    # 下一轮：未回答的 tool_call 被补上「已停止」再交给模型，照常回覆
    assert chat_mod.chat(7, tid, "換個話題")["reply"] == "好的"
    tm = [m for m in llm.calls[-1] if isinstance(m, ToolMessage)]
    assert tm and "停止" in tm[0].content


def test_stop_during_tools_skips_second_model_call(client, scripted_llm):
    """工具执行中按停止：工具照常跑完，但不再呼叫模型，回覆是「（已停止）」，卡片照样显示"""
    import threading

    from app.agent import chat as chat_mod
    calls = []

    def policy(messages):
        calls.append(1)
        if isinstance(messages[-1], HumanMessage):
            return _call("view_fridge", {})
        raise AssertionError("停止后不该再呼叫模型")

    scripted_llm(policy)
    events = _run_stream(8, _tid(), "看冰箱", threading.Event(), stop_on=lambda e: e == "status")
    done = events[-1][1]
    assert len(calls) == 1 and done["reply"] == chat_mod.STOPPED_REPLY
    assert done["cards"][0]["type"] == "fridge"


def test_stream_endpoint_disconnect_sets_cancel(client, scripted_llm):
    """串流端点：前端读完/断线时一定会 set cancel，这一轮在背景照样收尾、写进记忆"""
    scripted_llm(lambda messages: "好")
    h, tid = _guest(client), _tid()
    with client.stream("POST", "/api/chat/stream", json={"message": "嗨", "thread_id": tid}, headers=h) as r:
        next(r.iter_lines())   # 只读第一行就断线
    for _ in range(50):
        if len(client.get(f"/api/chat/{tid}", headers=h).json()["messages"]) == 2:
            break
        time.sleep(0.05)
    assert len(client.get(f"/api/chat/{tid}", headers=h).json()["messages"]) == 2


def test_turns_on_same_thread_are_serialized(client, scripted_llm):
    """同一段对话的两轮不会同时跑（停止后马上重来，要等上一轮收尾）"""
    import threading

    from app.agent import chat as chat_mod
    active, peak = [0], [0]
    lock = threading.Lock()

    def policy(messages):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.2)
        with lock:
            active[0] -= 1
        return "好"

    scripted_llm(policy)
    tid = _tid()
    ts = [threading.Thread(target=chat_mod.chat, args=(9, tid, f"訊息{i}")) for i in range(3)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert peak[0] == 1
    assert len(chat_mod.get_history(9, tid)) == 6


# ---------- 快捷回覆 ----------

def test_follow_ups_by_card_type():
    from app.agent.chat_extras import follow_ups
    have = {"name": "番茄", "is_existing": True}
    miss = {"name": "蔥", "is_existing": False}
    two = {"type": "recipes", "data": {"matched_recipes": [
        {"title": "番茄炒蛋", "ingredients_used": [have, miss]}, {"title": "番茄湯", "ingredients_used": [have]}]}}
    # 「就做 X」「换一组」是推荐卡片下方的按钮，快捷回覆不再重复
    assert follow_ups([two]) == ["幫我把缺的食材列成購物清單", "有更快就能做好的嗎？", "有沒有清淡一點的？"]
    one = {"type": "recipes", "data": {"matched_recipes": [{"title": "番茄湯", "ingredients_used": [have]}]}}
    assert follow_ups([one]) == ["有更快就能做好的嗎？", "有沒有清淡一點的？"]
    detail = {"type": "recipe_detail", "data": {"matched_recipes": [{"title": "x", "ingredients_used": [miss]}]}}
    assert follow_ups([detail])[0] == "沒有蔥可以用什麼代替？"
    assert follow_ups([{"type": "fridge", "data": {"items": []}}])[0] == "我手邊有番茄和雞蛋"
    # 照片那一轮：先确认清单，不给快捷回覆；没有卡片也不给
    assert follow_ups([{"type": "vision", "data": {"items": []}}, two]) == []
    assert follow_ups([]) == []
    # 推荐 + 冰箱同一轮：以推荐为主
    assert follow_ups([{"type": "fridge", "data": {"items": [1]}}, two])[0] == "幫我把缺的食材列成購物清單"


# ---------- 主动问候 ----------

def test_greeting_mentions_expiring_items(client):
    h = _guest(client)
    g = client.get("/api/greeting", headers=h).json()
    assert "冰箱" in g["text"] and 1 <= len(g["suggestions"]) <= 4

    client.post("/api/fridge/items", json={"name": "雞胸肉", "amount": "300", "unit": "g", "shelf_days": 1}, headers=h)
    client.post("/api/fridge/items", json={"name": "番茄", "amount": "2", "unit": "顆", "shelf_days": 30}, headers=h)
    g = client.get("/api/greeting", headers=h).json()
    assert "雞胸肉" in g["text"] and "番茄" not in g["text"] and "快過期" in g["text"]
    assert g["suggestions"][0] == "用快過期的雞胸肉煮一餐"


def test_greeting_weather(monkeypatch, client):
    import app.core.envtools as env
    monkeypatch.setattr(env, "get_weather", lambda *a, **k: {"city": "新竹", "temp_c": "33", "hint": ""})
    g = client.get("/api/greeting", headers={**_guest(client), "X-User-City": "%E6%96%B0%E7%AB%B9"}).json()
    assert "天氣好熱，想吃清爽一點的" in g["suggestions"]


def test_new_events_whitelisted(client):
    for name in ("followup_click", "regenerate", "edit_message", "stop_generation", "copy_reply", "thread_switch"):
        assert client.post("/api/events", json={"name": name, "props": {}}).status_code == 200
