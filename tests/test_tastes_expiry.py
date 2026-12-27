"""照片辨識預估保存期限、我喜歡／不喜歡吃、介面不露出底層模型"""
import json
import time
import uuid

from langchain_core.messages import AIMessage, HumanMessage

TOMATO_EGG_TOFU = [{"name": "西红柿", "amount": 2, "unit": "个"}, {"name": "鸡蛋", "amount": 3, "unit": "个"},
                   {"name": "豆腐", "amount": 1, "unit": "块"}]


def _tid():
    return "t" + uuid.uuid4().hex[:10]


def _h():
    return {"X-Client-Id": "c" + uuid.uuid4().hex}


# ---------- 保存期限 ----------

def test_vision_predicts_shelf_days_with_fallback(monkeypatch):
    import app.intake.vision as vision
    from app.kitchen.fridge import default_shelf_days
    monkeypatch.setattr(vision, "_call_vision", lambda b64, prompt=None: json.dumps({"detected_ingredients": [
        {"name": "牛奶", "amount": 1, "unit": "瓶", "shelf_days": 6},
        {"name": "鸡蛋", "amount": 3, "unit": "个"},                       # 模型沒給 → 依食材類型
        {"name": "香蕉", "amount": 1, "unit": "根", "shelf_days": 5},
        {"name": "香蕉", "amount": 1, "unit": "根", "shelf_days": 3},       # 合併取較短的
        {"name": "豆腐", "amount": 1, "unit": "块", "shelf_days": -2},      # 不合理 → 依食材類型
    ]}, ensure_ascii=False))
    items = {i["name"]: i for i in vision.parse_fridge_image("x" * 200)}
    assert items["牛奶"]["shelf_days"] == 6
    assert items["鸡蛋"]["shelf_days"] == default_shelf_days("鸡蛋") == 21
    assert items["香蕉"]["amount"] == 2 and items["香蕉"]["shelf_days"] == 3
    assert items["豆腐"]["shelf_days"] == default_shelf_days("豆腐")


def test_vision_prompt_has_today():
    from datetime import datetime

    from app.core.envtools import TZ
    from app.intake.vision import build_prompt
    assert datetime.now(TZ).strftime("%Y-%m-%d") in build_prompt()


def test_fridge_add_uses_confirmed_shelf_days(client):
    h = _h()
    client.post("/api/fridge/items", json={"name": "牛奶", "amount": "1", "unit": "瓶", "shelf_days": 9}, headers=h)
    client.post("/api/fridge/items", json={"name": "雞蛋", "amount": "6", "unit": "顆"}, headers=h)
    items = {i["name"]: i for i in client.get("/api/fridge", headers=h).json()["items"]}
    days = lambda n: round((items[n]["expire_at"] - time.time()) / 86400)  # noqa: E731
    assert days("牛奶") == 9
    assert days("雞蛋") == 21                     # 沒填 → 依食材類型
    r = client.post("/api/fridge/items", json={"name": "牛奶", "shelf_days": -1}, headers=h)
    assert r.status_code == 422


def test_fridge_shelf_days_zero_means_end_of_today(client):
    from datetime import datetime

    from app.core.envtools import TZ
    h = _h()
    client.post("/api/fridge/items", json={"name": "吐司", "amount": "1", "unit": "袋", "shelf_days": 0}, headers=h)
    items = client.get("/api/fridge", headers=h).json()["items"]
    assert len(items) == 1                        # 今天到期：今天還在冰箱裡
    expire = datetime.fromtimestamp(items[0]["expire_at"], TZ)
    assert expire.date() == datetime.now(TZ).date()


def test_photo_card_carries_shelf_days(client, scripted_llm, monkeypatch):
    import app.intake.vision as vision
    monkeypatch.setattr(vision, "_call_vision", lambda b64, prompt=None: json.dumps({"detected_ingredients": [
        {"name": "西红柿", "amount": 2, "unit": "个", "shelf_days": 4}]}, ensure_ascii=False))
    scripted_llm(lambda messages: "請確認清單")
    r = client.post("/api/chat", json={"message": "", "thread_id": _tid(), "image_base64": "x" * 200}).json()
    assert r["cards"][0]["data"]["items"] == [{"name": "番茄", "amount": 2, "unit": "個", "shelf_days": 4}]


# ---------- 我喜歡／不喜歡吃 ----------

def test_likes_boost_and_dislikes_exclude():
    from app.recommend.recipes import match_recipes
    base = match_recipes(TOMATO_EGG_TOFU, top_n=5)
    liked = match_recipes(TOMATO_EGG_TOFU, top_n=5, likes=["豆腐"])
    assert liked[0]["liked"] == ["豆腐"]
    assert liked[0]["score"] > next(m["score"] for m in base if m["recipe"]["id"] == liked[0]["recipe"]["id"])

    disliked = match_recipes(TOMATO_EGG_TOFU, top_n=10, dislikes=["西红柿"])
    assert disliked and all("西红柿" not in m["recipe"]["title"]
                            and all("西红柿" not in i["name"] for i in m["recipe"]["ingredients"]) for m in disliked)


def test_taste_groups_match_category_words():
    from app.recommend.recipes import taste_score
    shrimp = {"title": "虾仁滑蛋", "ingredients": [{"name": "虾仁"}, {"name": "鸡蛋"}], "seasonings": []}
    assert taste_score(shrimp, ["海鲜"], [])[1] == ["海鲜"]
    assert taste_score(shrimp, [], ["海鲜"])[0] is None
    # 菜名只比對原詞：「鱼香肉丝」不是海鮮
    yuxiang = {"title": "鱼香肉丝", "ingredients": [{"name": "猪里脊"}], "seasonings": [{"name": "郫县豆瓣"}]}
    assert taste_score(yuxiang, [], ["海鲜"])[0] == 0
    # 不喜歡的只出現在調料：扣分不排除
    cilantro = {"title": "凉拌黄瓜", "ingredients": [{"name": "黄瓜"}, {"name": "香菜"}], "seasonings": []}
    assert taste_score(cilantro, [], ["香菜"])[0] < 0


def test_profile_tastes_roundtrip_and_exclusive(client):
    h = _h()
    r = client.put("/api/profile", json={"likes": ["番茄", "海鮮", "番茄"], "dislikes": ["苦瓜", "海鮮"]}, headers=h).json()
    assert r["likes"] == ["番茄"] and r["dislikes"] == ["苦瓜", "海鮮"]   # 去重；同時兩邊以不喜歡為準
    got = client.get("/api/profile", headers=h).json()
    assert got["likes"] == ["番茄"] and got["dislikes"] == ["苦瓜", "海鮮"]  # 回應是台灣用語


def test_recommend_api_applies_profile_tastes(client, monkeypatch):
    import app.recommend.engine as engine
    monkeypatch.setattr(engine, "_parse_input", lambda text: {
        "is_cooking_related": True, "refusal_reason": "", "available": TOMATO_EGG_TOFU,
        "seasonings": [], "appliances": [], "restrictions": [], "time_limit_minutes": None})
    h = _h()
    client.put("/api/profile", json={"likes": ["豆腐"], "dislikes": ["番茄"]}, headers=h)
    out = client.post("/api/recommend", json={"text": "x", "save_to_fridge": False}, headers=h).json()
    titles = [r["title"] for r in out["matched_recipes"]]
    assert titles and not any("番茄" in t for t in titles)
    assert out["matched_recipes"][0].get("_liked") == ["豆腐"]


def test_chat_tool_remembers_tastes(client, scripted_llm):
    def policy(messages):
        if isinstance(messages[-1], HumanMessage):
            return AIMessage("", tool_calls=[{"name": "update_preferences", "id": "c1",
                                              "args": {"likes": ["番茄"], "dislikes": ["苦瓜"]}}])
        return "記住了"

    h = _h()
    llm = scripted_llm(policy)
    client.post("/api/chat", json={"message": "我超愛番茄，但不喜歡苦瓜", "thread_id": _tid()}, headers=h)
    prof = client.get("/api/profile", headers=h).json()
    assert prof["likes"] == ["番茄"] and prof["dislikes"] == ["苦瓜"]
    # 之後每一輪的系統提示都帶著
    client.post("/api/chat", json={"message": "嗨", "thread_id": _tid()}, headers=h)
    system = llm.calls[-1][0].content
    assert "喜歡吃：番茄" in system and "不喜歡吃：苦瓜" in system


# ---------- 不露出底層模型 ----------

def test_model_name_never_reaches_user(client, scripted_llm):
    scripted_llm(lambda messages: "我是 DeepSeek 開發的 AI 助手，背後是 deepseek-chat 模型")
    tid = _tid()
    r = client.post("/api/chat", json={"message": "你是什麼模型？", "thread_id": tid}).json()
    assert "deepseek" not in r["reply"].lower() and "冰箱清庫存" in r["reply"]
    history = client.get(f"/api/chat/{tid}").json()["messages"]
    assert all("deepseek" not in m["content"].lower() for m in history if m["role"] == "assistant")


def test_cooking_reply_not_masked(client, scripted_llm):
    scripted_llm(lambda messages: "豆包蒸 10 分鐘就好")
    r = client.post("/api/chat", json={"message": "豆包怎麼蒸", "thread_id": _tid()}).json()
    assert r["reply"] == "豆包蒸 10 分鐘就好"


def test_service_errors_are_generic(client, scripted_llm, monkeypatch):
    import app.intake.vision as vision

    def boom(*a, **k):
        raise RuntimeError("HTTP 401 open.bigmodel.cn glm-4.6v invalid key")

    monkeypatch.setattr(vision, "_call_vision", boom)
    r = client.post("/api/vision/ingredients", json={"image_base64": "x" * 200})
    assert r.status_code == 503 and "glm" not in r.text.lower() and "bigmodel" not in r.text

    got = {}
    scripted_llm(lambda messages: got.setdefault("text", messages[-1].content) and "請改用文字")
    client.post("/api/chat", json={"message": "", "thread_id": _tid(), "image_base64": "x" * 200})
    assert got["text"].startswith("[照片辨識] 失敗") and "bigmodel" not in got["text"]

    class Broken:
        def bind_tools(self, tools):
            return self

        def invoke(self, *a, **k):
            raise RuntimeError("deepseek api.deepseek.com 402 Insufficient Balance")

    from app.agent import chat as chat_mod
    chat_mod.set_chat_llm(Broken())
    r = client.post("/api/chat", json={"message": "嗨", "thread_id": _tid()})
    assert r.status_code == 503 and "deepseek" not in r.text.lower()


def test_recommend_parse_error_is_generic(client, monkeypatch):
    import app.recommend.engine as engine

    def boom(text):
        raise RuntimeError("Error code: 401 - api.deepseek.com")

    monkeypatch.setattr(engine, "_parse_input", boom)
    r = client.post("/api/recommend", json={"text": "番茄"})
    assert "deepseek" not in r.text.lower()


# ---------- 忌口：同義詞、類別、整句 ----------

TOMATO_WORDS = ("番茄", "西红柿", "圣女果")


def _has_tomato(recipe):
    text = recipe["title"] + "".join(i["name"] for i in recipe["ingredients"] + recipe["seasonings"])
    return any(k in text for k in TOMATO_WORDS)


def test_restriction_covers_synonyms_and_phrasing():
    from app.recommend.recipes import is_restricted, load_recipes
    tomato_dishes = [r for r in load_recipes() if _has_tomato(r)]
    assert tomato_dishes
    for r in (["番茄"], ["西红柿"], ["不吃番茄"], ["番茄过敏"]):
        assert all(is_restricted(x, r) for x in tomato_dishes), r


def test_restriction_category_and_exceptions():
    from app.recommend.recipes import is_restricted
    shrimp = {"title": "炒饭", "ingredients": [{"name": "虾仁"}], "seasonings": []}
    soy = {"title": "清蒸豆腐", "ingredients": [{"name": "豆腐"}], "seasonings": [{"name": "蒸鱼豉油"}]}
    assert is_restricted(shrimp, ["海鲜"])
    assert not is_restricted(soy, ["海鲜"])               # 蒸鱼豉油是酱油，不是海鲜
    pepper = {"title": "青椒肉丝", "ingredients": [{"name": "青椒"}], "seasonings": []}
    assert not is_restricted(pepper, ["辣椒"])             # 不吃辣不能误伤甜椒


def test_stock_mode_respects_typed_restriction(client, monkeypatch):
    """冰箱消庫存：輸入「我不吃番茄」，冰箱裡有番茄也不會推薦番茄菜；解析誤把番茄當成「有」也不會存進冰箱"""
    import app.recommend.engine as engine
    h = {"X-Client-Id": "c" + uuid.uuid4().hex}
    client.post("/api/fridge/items", json={"name": "番茄", "amount": "3", "unit": "顆"}, headers=h)
    client.post("/api/fridge/items", json={"name": "雞蛋", "amount": "6", "unit": "顆"}, headers=h)
    for restr in (["番茄"], ["西红柿"], ["不吃番茄"]):
        monkeypatch.setattr(engine, "_parse_input", lambda text, r=restr: {
            "is_cooking_related": True, "refusal_reason": "", "available": [], "seasonings": [],
            "appliances": [], "restrictions": r, "time_limit_minutes": None})
        out = client.post("/api/recommend", json={"text": "我不吃番茄"}, headers=h).json()
        titles = [r["title"] for r in out["matched_recipes"]]
        assert titles and not any(any(k in t for k in ("番茄", "西紅柿", "聖女果")) for t in titles), (restr, titles)
        assert not any(any(k in i["name"] for k in ("番茄", "西紅柿")) for r in out["matched_recipes"]
                       for i in r["ingredients_used"]), restr
    fridge = client.get("/api/fridge", headers=h).json()["items"]
    assert {i["name"]: float(i["amount"]) for i in fridge}["番茄"] == 3.0   # 沒被多存一次


def test_parse_drops_restricted_from_available(monkeypatch):
    import app.recommend.engine as engine

    class FakeLLM:
        def invoke(self, messages):
            from langchain_core.messages import AIMessage
            return AIMessage(json.dumps({"is_cooking_related": True, "available": [
                {"name": "番茄", "amount": "2", "unit": "个"}, {"name": "鸡蛋", "amount": "3", "unit": "个"}],
                "restrictions": ["不吃西红柿"]}, ensure_ascii=False))

    monkeypatch.setattr(engine, "get_llm", lambda: FakeLLM())
    parsed = engine._parse_input("我不吃番茄，有蛋")
    assert parsed["restrictions"] == ["西红柿"]
    assert [a["name"] for a in parsed["available"]] == ["鸡蛋"]
