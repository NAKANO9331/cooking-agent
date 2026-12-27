"""对话机器人：选项按钮（追问/选择）、对话摘要记忆、跨对话近期纪录、开场问候问「上次做的菜」"""
import uuid

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage


def _tid():
    return "t" + uuid.uuid4().hex[:10]


def _guest():
    return {"X-Client-Id": "c" + uuid.uuid4().hex}


def _call(name, args):
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": f"call_{uuid.uuid4().hex[:8]}"}])


def _system(messages) -> str:
    return next((m.content for m in messages if isinstance(m, SystemMessage)), "")


def _is_summary_call(messages) -> bool:
    return _system(messages).startswith("【對話摘要任務】")


# ---------- 选项按钮 ----------

def test_offer_choices_card(client, scripted_llm):
    def policy(messages):
        last = messages[-1]
        if isinstance(last, HumanMessage):
            return _call("offer_choices", {"question": "今天几个人吃？", "options": ["1 人", "2 人", "2 人", " ", "3–4 人"]})
        assert "不要重列選項" in last.content
        return "今天幾個人吃呢？"

    scripted_llm(policy)
    r = client.post("/api/chat", json={"message": "幫我想晚餐", "thread_id": _tid()}, headers=_guest()).json()
    card = r["cards"][0]
    assert card["type"] == "choices"
    assert card["data"] == {"question": "今天幾個人吃？", "options": ["1 人", "2 人", "3–4 人"]}   # 去重、去空白、轉繁體
    assert r["suggestions"] == []   # 有选项按钮就不再给快捷回覆
    assert r["reply"] == "今天幾個人吃呢？"


def test_offer_choices_needs_two_options():
    from app.agent.chat_tools import offer_choices
    msg = offer_choices.invoke({"type": "tool_call", "id": "x", "name": "offer_choices",
                                "args": {"question": "要嗎？", "options": ["好"]}})
    assert msg.artifact is None and "直接用文字" in msg.content
    msg = offer_choices.invoke({"type": "tool_call", "id": "y", "name": "offer_choices",
                                "args": {"question": "選哪個？", "options": [f"選項{i}" for i in range(8)]}})
    assert len(msg.artifact["data"]["options"]) == 5


def test_system_prompt_covers_small_talk_and_clarifying():
    from app.agent.chat import SYSTEM_PROMPT
    assert "【閒聊】" in SYSTEM_PROMPT and "好累" in SYSTEM_PROMPT
    assert "【先問清楚】" in SYSTEM_PROMPT and "offer_choices" in SYSTEM_PROMPT
    assert "【記得之前的事】" in SYSTEM_PROMPT


# ---------- 对话摘要 ----------

def test_long_thread_is_summarized(client, scripted_llm, monkeypatch):
    from app.agent import chat_memory
    monkeypatch.setattr(chat_memory, "SUMMARY_TRIGGER", 6)
    monkeypatch.setattr(chat_memory, "KEEP_RECENT", 4)
    summary_inputs, seen = [], []

    def policy(messages):
        if _is_summary_call(messages):
            summary_inputs.append(messages[-1].content)
            return "- 使用者不吃辣、3 个人吃"     # 简体：存进去前要转台湾用语
        seen.append(messages)
        return "好"

    scripted_llm(policy)
    h, tid = _guest(), _tid()
    for i in range(3):   # 每轮 2 则：第 3 轮后共 6 则，还没超过门槛
        client.post("/api/chat", json={"message": f"第{i}句", "thread_id": tid}, headers=h)
    assert not summary_inputs
    client.post("/api/chat", json={"message": "我不吃辣，3 個人吃", "thread_id": tid}, headers=h)
    assert len(summary_inputs) == 1                        # 8 则 > 6：摘要较早的部分
    assert "第0句" in summary_inputs[0] and "3 個人吃" not in summary_inputs[0]   # 最近的留原文

    uid = client.get("/api/auth/me", headers=h).json()["user_id"]
    summary, upto = chat_memory.get_summary(f"u{uid}:{tid}")
    assert summary == "- 使用者不吃辣、3 個人吃" and upto == 4

    client.post("/api/chat", json={"message": "那晚餐呢", "thread_id": tid}, headers=h)
    sent = seen[-1]
    assert "【先前對話摘要】" in _system(sent) and "不吃辣" in _system(sent)
    humans = [m.content for m in sent if isinstance(m, HumanMessage)]
    assert humans[0] == "第2句"                            # 已摘要的讯息不再送给模型
    # 画面上的纪录完整保留
    hist = client.get(f"/api/chat/{tid}", headers=h).json()["messages"]
    assert [m["content"] for m in hist if m["role"] == "user"][0] == "第0句"

    # 删除对话：摘要一起删
    client.delete(f"/api/chat/{tid}", headers=h)
    assert chat_memory.get_summary(f"u{uid}:{tid}") == ("", 0)


def test_summary_failure_does_not_break_chat(client, scripted_llm, monkeypatch):
    from app.agent import chat_memory
    monkeypatch.setattr(chat_memory, "SUMMARY_TRIGGER", 2)
    monkeypatch.setattr(chat_memory, "KEEP_RECENT", 2)

    def policy(messages):
        if _is_summary_call(messages):
            raise RuntimeError("summary down")
        return "好"

    scripted_llm(policy)
    h, tid = _guest(), _tid()
    for i in range(3):
        r = client.post("/api/chat", json={"message": f"句{i}", "thread_id": tid}, headers=h)
        assert r.status_code == 200 and r.json()["reply"] == "好"


def test_unsummarized_ignores_stale_summary():
    from app.agent import chat_memory
    key = "u0:" + _tid()
    msgs = [HumanMessage("a"), AIMessage("b")]
    chat_memory.save_summary(key, "舊摘要", 10)          # 纪录被撤回，比摘要范围还短
    assert chat_memory.unsummarized(msgs, key) == ("", msgs)
    chat_memory.save_summary(key, "摘要", 1)
    assert chat_memory.unsummarized(msgs, key) == ("摘要", msgs[1:])
    chat_memory.delete_summary(key)


def test_summary_transcript_keeps_tool_names():
    from app.agent.chat_memory import _render
    call = _call("recommend_recipes", {})
    text = _render([HumanMessage("番茄"), call,
                    ToolMessage("x" * 500, tool_call_id=call.tool_calls[0]["id"], name="recommend_recipes"),
                    AIMessage("推薦番茄炒蛋")])
    assert "使用者：番茄" in text and "recommend_recipes" in text and "助理：推薦番茄炒蛋" in text
    assert "x" * 301 not in text   # 工具结果截短


# ---------- 跨对话：近期纪录 ----------

def _cook(client, h):
    rid = client.get("/api/recipes").json()["recipes"][0]
    assert client.post("/api/fridge/consume", json={"recipe_id": rid["id"]}, headers=h).status_code == 200
    return rid["title"]


def test_recent_activity_in_system_prompt(client, scripted_llm):
    seen = []

    def policy(messages):
        seen.append(_system(messages))
        return "好"

    scripted_llm(policy)
    h = _guest()
    old, new = _tid(), _tid()
    client.post("/api/chat", json={"message": "苦瓜怎麼處理才不苦", "thread_id": old}, headers=h)
    title = _cook(client, h)

    client.post("/api/chat", json={"message": "嗨", "thread_id": new}, headers=h)
    prompt = seen[-1]
    assert "近期紀錄：\n" in prompt and f"最近做過的菜：{title}（今天）" in prompt
    assert "「苦瓜怎麼處理才不苦」（今天）" in prompt
    assert "「嗨」" not in prompt                         # 不列出目前这段对话

    # 撤销扣库存 → 不算做过
    client.post("/api/undo", json={}, headers=h)
    client.post("/api/chat", json={"message": "再一句", "thread_id": new}, headers=h)
    assert "最近做過的菜" not in seen[-1]


def test_recent_activity_isolated_per_user(client, scripted_llm):
    seen = []
    scripted_llm(lambda messages: seen.append(_system(messages)) or "好")
    a, b = _guest(), _guest()
    _cook(client, a)
    client.post("/api/chat", json={"message": "我的秘密對話", "thread_id": _tid()}, headers=a)
    client.post("/api/chat", json={"message": "嗨", "thread_id": _tid()}, headers=b)
    assert "近期紀錄：\n" not in seen[-1] and "我的秘密對話" not in seen[-1]


def test_greeting_asks_about_recent_dish(client):
    h = _guest()
    title = _cook(client, h)
    g = client.get("/api/greeting", headers=h).json()
    assert f"今天做的{title}還順利嗎？" in g["text"]
    assert f"{title}很好吃！" in g["suggestions"]


def test_new_events_whitelisted(client):
    for name in ("choice_click", "recipe_pick", "recipe_more", "voice_chat_start", "voice_chat_end"):
        assert client.post("/api/events", json={"name": name, "props": {}}).status_code == 200
