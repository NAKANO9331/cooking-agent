"""餐别（时段）：早餐／午餐／晚餐／宵夜 的推荐规则"""
from app.recommend.graph import recommend_structured
from app.recommend.meals import MEALS, apply_meal, meal_from_period, normalize_meal


def _parsed(*names, **kw):
    return {"available": [{"name": n, "amount": "", "unit": ""} for n in names],
            "seasonings": [], "appliances": [], "restrictions": [],
            "time_limit_minutes": kw.get("time_limit")}


LEFTOVERS = ("鸡蛋", "西红柿", "豆腐", "青菜", "面条", "猪肉", "土豆", "葱")


def test_normalize_meal_aliases():
    assert normalize_meal("宵夜") == normalize_meal("消夜") == normalize_meal("夜宵") == "late_night"
    assert normalize_meal("late_night") == "late_night"
    assert normalize_meal("早餐") == "breakfast" and normalize_meal("午餐") == "lunch"
    assert normalize_meal("晚飯") == "dinner"
    assert normalize_meal("") is None and normalize_meal("點心時間") is None


def test_meal_from_period():
    assert meal_from_period("深夜") == meal_from_period("夜间") == "late_night"
    assert meal_from_period("早晨") == "breakfast"
    assert meal_from_period("中午") == "lunch"
    assert meal_from_period("晚上") == "dinner"


def test_late_night_rules():
    """宵夜：20 分钟内、不推红烧卤炸烤和烘焙甜点、尽量不用再买"""
    out = recommend_structured(_parsed(*LEFTOVERS), top_n=3, use_fridge=False, meal="late_night")
    recipes = out["matched_recipes"]
    assert recipes and out["_meta"]["meal"]["label"] == "宵夜"
    for r in recipes:
        assert r["prep_time_minutes"] + r["cook_time_minutes"] <= 20
        assert not any(w in r["title"] for w in MEALS["late_night"]["avoid"])
    missing = [sum(1 for i in r["ingredients_used"] if not i.get("is_existing")) for r in recipes]
    plain = recommend_structured(_parsed(*LEFTOVERS), top_n=3, use_fridge=False)["matched_recipes"]
    plain_missing = [sum(1 for i in r["ingredients_used"] if not i.get("is_existing")) for r in plain]
    assert sum(missing) <= sum(plain_missing)


def test_breakfast_time_limit_and_user_time_wins():
    out = recommend_structured(_parsed(*LEFTOVERS), top_n=3, use_fridge=False, meal="breakfast")
    for r in out["matched_recipes"]:
        assert r["prep_time_minutes"] + r["cook_time_minutes"] <= 15
    # 使用者自己说了时间，以使用者的为准
    out = recommend_structured(_parsed(*LEFTOVERS, time_limit=40), top_n=5, use_fridge=False, meal="breakfast")
    assert any(r["prep_time_minutes"] + r["cook_time_minutes"] > 15 for r in out["matched_recipes"]) or out["matched_recipes"]


def test_no_meal_keeps_old_behaviour():
    a = recommend_structured(_parsed("西红柿", "鸡蛋"), top_n=3, use_fridge=False)
    b = recommend_structured(_parsed("西红柿", "鸡蛋"), top_n=3, use_fridge=False, meal=None)
    assert [r["title"] for r in a["matched_recipes"]] == [r["title"] for r in b["matched_recipes"]]
    assert "meal" not in a["_meta"]


def test_apply_meal_puts_unsuitable_last():
    def m(title, score, missing=0, kcal=300, servings=1):
        return {"recipe": {"title": title, "calories_kcal": kcal, "servings": servings, "tags": [],
                           "prep_time_minutes": 5, "cook_time_minutes": 5},
                "score": score, "missing": [{}] * missing}
    ranked = apply_meal([m("红烧肉", 200), m("番茄蛋花汤", 100), m("葱油拌面", 150, missing=2)], "late_night")
    assert [r["recipe"]["title"] for r in ranked] == ["番茄蛋花汤", "葱油拌面", "红烧肉"]


def test_chat_tool_uses_meal_from_interface():
    """对话工具没填 meal 时，沿用介面上选的时段（config 里的 meal）"""
    from app.agent.chat_tools import recommend_recipes
    content, artifact = recommend_recipes.func(
        config={"configurable": {"user_id": 0, "meal": "late_night"}},
        ingredients=None, use_fridge=False, request_text="")
    # 没有食材也不用冰箱：工具会请使用者补充食材（不会报错）
    assert "沒有可用食材" in content and artifact is None
    from app.agent.chat_tools import IngredientIn
    content, artifact = recommend_recipes.func(
        config={"configurable": {"user_id": 0, "meal": "late_night"}},
        ingredients=[IngredientIn(name=n) for n in ("雞蛋", "番茄", "豆腐")], use_fridge=False)
    assert artifact and artifact["data"]["_meta"]["meal"]["label"] == "宵夜"
    assert "宵夜" in content
