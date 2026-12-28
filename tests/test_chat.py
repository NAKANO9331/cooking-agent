"""对话机器人：工具循环、多轮记忆（指代）、冰箱操作与撤销、照片、长期偏好

LLM 用 ScriptedLLM 代替：policy 看「目前收到的讯息」决定要呼叫哪个工具，
所以能验证：工具真的被执行、结果真的回到 LLM、上一轮的内容真的被记住。
"""
import json
import uuid

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage


def _call(name, args, cid=None):
    return AIMessage("", tool_calls=[{"name": name, "args": args, "id": cid or f"call_{uuid.uuid4().hex[:8]}"}])


def _last(messages, cls):
    return next((m for m in reversed(messages) if isinstance(m, cls)), None)


def _tid():
    return "t" + uuid.uuid4().hex[:10]


def test_recommend_then_followup_uses_memory(client, scripted_llm):
    def policy(messages):
        last = messages[-1]
        if isinstance(last, HumanMessage) and "番茄" in last.content:
            return _call("recommend_recipes", {"ingredients": [
                {"name": "番茄", "amount": "2", "unit": "顆"}, {"name": "雞蛋", "amount": "3", "unit": "顆"}],
                "use_fridge": False})
        if isinstance(last, HumanMessage) and "第二道" in last.content:
            # 从「记忆」里找上一轮推荐结果的第二道 recipe_id
            prev = [m for m in messages if isinstance(m, ToolMessage) and m.name == "recommend_recipes"]
            assert prev, "上一轮的工具结果应该还在对话记忆里"
            rid = json.loads(prev[-1].content)["recipes"][1]["recipe_id"]
            return _call("get_recipe_steps", {"recipe_id": rid})
        if isinstance(last, ToolMessage):
            return f"整理好了：{last.content[:30]}"
        return "嗨"

    llm = scripted_llm(policy)
    tid = _tid()
    r1 = client.post("/api/chat", json={"message": "我有番茄2顆、雞蛋3顆，可以煮什麼？", "thread_id": tid}).json()
    assert r1["tools_used"] == ["recommend_recipes"]
    recipes = r1["cards"][0]["data"]["matched_recipes"]
    assert r1["cards"][0]["type"] == "recipes" and len(recipes) >= 2
    # 工具结果给 LLM 前已转台湾用语
    tool_msg = _last(llm.calls[-1], ToolMessage)
    assert "西红柿" not in tool_msg.content

    r2 = client.post("/api/chat", json={"message": "第二道怎麼做？", "thread_id": tid}).json()
    assert r2["tools_used"] == ["get_recipe_steps"]
    assert r2["cards"][0]["data"]["matched_recipes"][0]["id"] == recipes[1]["id"]

    hist = client.get(f"/api/chat/{tid}").json()["messages"]
    assert [m["role"] for m in hist] == ["user", "assistant", "user", "assistant"]
    assert hist[1]["cards"][0]["type"] == "recipes"


def test_threads_are_isolated(client, scripted_llm):
    seen = []

    def policy(messages):
        seen.append(sum(isinstance(m, HumanMessage) for m in messages))
        return "好"

    scripted_llm(policy)
    a, b = _tid(), _tid()
    client.post("/api/chat", json={"message": "一", "thread_id": a})
    client.post("/api/chat", json={"message": "二", "thread_id": a})
    client.post("/api/chat", json={"message": "三", "thread_id": b})
    assert seen == [1, 2, 1]
    client.delete(f"/api/chat/{a}")
    assert client.get(f"/api/chat/{a}").json()["messages"] == []


def test_update_fridge_and_undo(client, scripted_llm):
    def policy(messages):
        last = messages[-1]
        if isinstance(last, HumanMessage) and "買了" in last.content:
            return _call("update_fridge", {"add": [{"name": "高麗菜", "amount": "1", "unit": "顆"}]})
        if isinstance(last, HumanMessage) and "撤銷" in last.content:
            return _call("undo_last_action", {})
        return "完成"

    scripted_llm(policy)
    tid = _tid()
    client.post("/api/chat", json={"message": "我剛買了一顆高麗菜", "thread_id": tid})
    names = [i["name"] for i in client.get("/api/fridge").json()["items"]]
    assert "高麗菜" in names
    client.post("/api/chat", json={"message": "幫我撤銷", "thread_id": tid})
    names = [i["name"] for i in client.get("/api/fridge").json()["items"]]
    assert "高麗菜" not in names


def test_preferences_are_long_term(client, scripted_llm):
    def policy(messages):
        last = messages[-1]
        if isinstance(last, HumanMessage) and "過敏" in last.content:
            return _call("update_preferences", {"restrictions": ["蝦"], "household_size": 3})
        return "記住了"

    llm = scripted_llm(policy)
    client.post("/api/chat", json={"message": "我對蝦過敏，家裡三個人", "thread_id": _tid()})
    assert client.get("/api/profile").json()["restrictions"] == ["虾"] or \
        client.get("/api/profile").json()["restrictions"] == ["蝦"]
    # 换一个全新对话，系统提示里仍带着长期偏好
    client.post("/api/chat", json={"message": "嗨", "thread_id": _tid()})
    system = llm.calls[-1][0].content
    assert "蝦" in system and "3 人" in system
    client.put("/api/profile", json={"restrictions": [], "household_size": 2})


def test_profile_restrictions_filter_recommendations(client, scripted_llm):
    client.put("/api/profile", json={"restrictions": ["蝦"]})

    def policy(messages):
        if isinstance(messages[-1], HumanMessage):
            return _call("recommend_recipes", {"ingredients": [{"name": "蝦仁", "amount": "200", "unit": "g"},
                                                               {"name": "雞蛋", "amount": "3", "unit": "顆"}],
                                               "use_fridge": False, "top_n": 5})
        return "好"

    scripted_llm(policy)
    r = client.post("/api/chat", json={"message": "推薦", "thread_id": _tid()}).json()
    for rec in r["cards"][0]["data"]["matched_recipes"] if r["cards"] else []:
        assert all("蝦" not in i["name"] for i in rec["ingredients_used"])
    client.put("/api/profile", json={"restrictions": []})


def test_photo_is_merged_into_message(client, scripted_llm, monkeypatch):
    import app.intake.vision as vision
    monkeypatch.setattr(vision, "parse_fridge_image",
                        lambda b64: [{"name": "西红柿", "amount": 2, "unit": "个"}])
    got = {}

    def policy(messages):
        got["text"] = messages[-1].content
        return "我看到番茄，要放進冰箱嗎？"

    scripted_llm(policy)
    r = client.post("/api/chat", json={"message": "", "thread_id": _tid(), "image_base64": "x" * 200}).json()
    assert got["text"].startswith("[照片辨識]") and "番茄" in got["text"]
    assert r["cards"][0]["type"] == "vision"
    assert r["cards"][0]["data"]["items"][0]["name"] == "番茄"   # 卡片也是台湾用语


def test_tool_error_does_not_crash(client, scripted_llm):
    def policy(messages):
        if isinstance(messages[-1], HumanMessage):
            return _call("get_recipe_steps", {"recipe_id": "recipe_不存在"})
        return "找不到這道"

    scripted_llm(policy)
    r = client.post("/api/chat", json={"message": "查", "thread_id": _tid()})
    assert r.status_code == 200 and r.json()["reply"] == "找不到這道"


def test_chat_without_api_key_returns_503(client, monkeypatch):
    from app.agent import chat as chat_mod
    chat_mod.set_chat_llm(None)
    monkeypatch.delenv("CHAT_API_KEY", raising=False)
    r = client.post("/api/chat", json={"message": "嗨", "thread_id": _tid()})
    assert r.status_code == 503 and "CHAT_API_KEY" not in r.json()["detail"]   # 設定細節不露到介面


def test_bad_thread_id_rejected(client):
    r = client.post("/api/chat", json={"message": "嗨", "thread_id": "../etc"})
    assert r.status_code == 400


def test_shopping_list_after_recommend_excludes_owned_and_staples(client, scripted_llm):
    def policy(messages):
        last = messages[-1]
        if isinstance(last, HumanMessage) and "有" in last.content:
            return _call("recommend_recipes", {"ingredients": [
                {"name": "番茄", "amount": "2", "unit": "顆"}, {"name": "雞蛋", "amount": "3", "unit": "顆"}],
                "use_fridge": False})
        if isinstance(last, HumanMessage) and "清單" in last.content:
            prev = [m for m in messages if isinstance(m, ToolMessage) and m.name == "recommend_recipes"]
            ids = [r["recipe_id"] for r in json.loads(prev[-1].content)["recipes"]]
            return _call("make_shopping_list", {"recipe_ids": ids})
        return "好"

    scripted_llm(policy)
    tid = _tid()
    r1 = client.post("/api/chat", json={"message": "我有番茄2顆、雞蛋3顆", "thread_id": tid}).json()
    fridge = [i["name"] for i in client.get("/api/fridge").json()["items"]]
    assert "番茄" in fridge and "雞蛋" in fridge          # 说「有」的食材记进冰箱
    r2 = client.post("/api/chat", json={"message": "幫我列清單", "thread_id": tid}).json()
    items = [it["name"] for c in r2["cards"][0]["data"]["categories"] for it in c["items"]]
    for owned_or_staple in ("番茄", "雞蛋", "鹽", "醬油", "沙拉油"):
        assert owned_or_staple not in items
    assert r1["cards"][0]["data"]["matched_recipes"]


def test_photo_items_with_same_name_are_merged(client, scripted_llm, monkeypatch):
    import app.intake.vision as vision
    monkeypatch.setattr(vision, "_call_vision", lambda b64, prompt=None: json.dumps({"detected_ingredients": [
        {"name": "香蕉", "amount": 1, "unit": "根"}, {"name": "鸡蛋", "amount": 3, "unit": "个"},
        {"name": "香蕉", "amount": 1, "unit": "根"}, {"name": "番茄", "amount": 1, "unit": "个"},
        {"name": "西红柿", "amount": 2, "unit": "个"}]}, ensure_ascii=False))
    got = {}

    def policy(messages):
        got["text"] = messages[-1].content
        return "好"

    scripted_llm(policy)
    r = client.post("/api/chat", json={"message": "", "thread_id": _tid(), "image_base64": "x" * 200}).json()
    items = {(i["name"], i["amount"]) for i in r["cards"][0]["data"]["items"]}
    assert items == {("香蕉", 2), ("雞蛋", 3), ("番茄", 3)}       # 同名合併，番茄／西紅柿也合併
    assert got["text"].count("香蕉") == 1


def test_photo_turn_confirms_first_then_recommends_from_fridge(client, scripted_llm, monkeypatch):
    """照片 → 先確認清單（這一輪沒有推薦工具）→ 放進冰箱 → 才推薦"""
    import app.intake.vision as vision
    monkeypatch.setattr(vision, "parse_fridge_image", lambda b64: [{"name": "西红柿", "amount": 2, "unit": "个"}])

    def policy(messages):
        last = messages[-1]
        if isinstance(last, HumanMessage) and "放進冰箱了" in last.content:
            return _call("recommend_recipes", {"use_fridge": True})
        if isinstance(last, ToolMessage):
            return "推薦好了"
        return "請在清單上確認後按「放進冰箱」"

    llm = scripted_llm(policy)
    h = {"X-Client-Id": "c" + uuid.uuid4().hex}
    tid = _tid()
    r1 = client.post("/api/chat", json={"message": "", "thread_id": tid, "image_base64": "x" * 200}, headers=h).json()
    assert r1["tools_used"] == [] and r1["cards"][0]["type"] == "vision"
    photo_tools = llm.bound[-1]
    assert "recommend_recipes" not in photo_tools and "update_fridge" not in photo_tools   # 照片這一輪拿不到
    assert "search_cooking_knowledge" in photo_tools                                      # 其他工具照常
    assert "可以煮什麼" not in llm.calls[-1][-1].content

    # 使用者在清單上確認 → 前端寫入冰箱 → 自動送出「已經放進冰箱了」
    client.post("/api/fridge/items", json={"name": "番茄", "amount": "2", "unit": "顆"}, headers=h)
    r2 = client.post("/api/chat", json={"message": "照片裡的食材已經放進冰箱了，請用冰箱裡的食材推薦菜色。",
                                        "thread_id": tid}, headers=h).json()
    assert r2["tools_used"] == ["recommend_recipes"] and "recommend_recipes" in llm.bound[-1]
    fridge = client.get("/api/fridge", headers=h).json()["items"]
    assert [(i["name"], float(i["amount"])) for i in fridge] == [("番茄", 2.0)]   # 沒有被重複加進冰箱


def test_unrelated_substitution_is_not_offered(monkeypatch):
    """向量检索总会回一笔，名称对不上就不能当成答案"""
    from app.agent.chat_tools import find_substitute
    from app.retrieval import rag
    monkeypatch.setattr(rag, "search", lambda *a, **k: [{"title": "金针菇", "content": "代换：没有金针菇时，可以用香菇代替。"}])
    assert "代換字典沒有" in find_substitute.invoke({"ingredient": "九層塔"})
    monkeypatch.setattr(rag, "search", lambda *a, **k: [{"title": "柠檬汁", "content": "代换：没有柠檬汁时，可以用白醋代替。"}])
    assert "白醋" in find_substitute.invoke({"ingredient": "檸檬"})
