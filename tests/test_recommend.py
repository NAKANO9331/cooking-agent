"""推荐流水线（不经 LLM 的结构化入口）与核心规则"""
from app.recommend.graph import _spice_level, recommend_structured


def _parsed(*names, **kw):
    return {"available": [{"name": n, "amount": "", "unit": ""} for n in names],
            "seasonings": [], "appliances": [], "restrictions": kw.get("restrictions", []),
            "time_limit_minutes": kw.get("time_limit")}


def test_recommend_basic():
    out = recommend_structured(_parsed("西红柿", "鸡蛋"), user_id=None, top_n=3, use_fridge=False)
    assert out["status"] == "success"
    assert len(out["matched_recipes"]) == 3
    for r in out["matched_recipes"]:
        assert "_diet" in r and "_cost" not in r      # 不再計算金額


def test_exclude_titles():
    first = recommend_structured(_parsed("西红柿", "鸡蛋"), top_n=1, use_fridge=False)["matched_recipes"][0]
    again = recommend_structured(_parsed("西红柿", "鸡蛋"), top_n=3, use_fridge=False,
                                 exclude_titles=[first["title"]])["matched_recipes"]
    assert first["title"] not in [r["title"] for r in again]


def test_no_spicy():
    out = recommend_structured(_parsed("猪肉", "豆腐", "青椒"), top_n=5, use_fridge=False, no_spicy=True)
    for r in out["matched_recipes"]:
        names = "".join(s["name"] for s in r["seasonings"])
        assert "辣" not in names and "花椒" not in names


def test_time_limit():
    out = recommend_structured(_parsed("鸡蛋", "西红柿", time_limit=15), top_n=3, use_fridge=False)
    for r in out["matched_recipes"]:
        assert r["prep_time_minutes"] + r["cook_time_minutes"] <= 15


def test_spice_level_ignores_sesame_and_pepper():
    assert _spice_level({"title": "凉拌菠菜", "seasonings": [{"name": "芝麻油"}, {"name": "白胡椒粉"}]}) == "不辣"
    assert _spice_level({"title": "麻辣豆腐", "seasonings": []}) == "辣"


def test_specify_matches_taiwan_title(client):
    # 前端送「番茄」→ 中介层转成内部名 → 仍能找到标题含「番茄」或「西红柿」的菜
    r = client.post("/api/specify", json={"dish": "番茄雞蛋湯"}).json()
    assert r["status"] == "success"
    assert any("番茄" in x["title"] for x in r["matched_recipes"])


def test_name_match_no_loose_substring():
    from app.recommend.recipes import _name_match
    assert _name_match("鸡蛋", "鸡蛋液") and _name_match("牛肉片", "牛肉")
    assert not _name_match("鸡蛋", "鸡")        # 原本的子串匹配会误配
    assert not _name_match("豆腐皮", "豆腐")
    assert not _name_match("番茄酱", "番茄")


def test_taiwan_unit_ke():
    from app.recommend.nutrition import grams_of
    assert grams_of("鸡蛋", 3, "顆") == 150       # 一颗蛋 = 一个
    assert grams_of("番茄", 2, "颗") == grams_of("西红柿", 2, "个")
    assert grams_of("卷心菜", 1, "颗") >= 800


def test_tomato_egg_recommends_tomato_dish():
    out = recommend_structured({"available": [{"name": "西红柿", "amount": 2, "unit": "颗"},
                                              {"name": "鸡蛋", "amount": 3, "unit": "颗"}],
                                "seasonings": [], "appliances": [], "restrictions": []},
                               top_n=3, use_fridge=False)
    top = out["matched_recipes"][0]
    assert all(i["is_existing"] for i in top["ingredients_used"])
    assert any(k in top["title"] for k in ("西红柿", "番茄", "蛋"))


def test_cabbage_synonyms_unified():
    from app.recommend.recipes import _norm
    assert _norm("包菜") == _norm("圆白菜") == _norm("高丽菜") == "卷心菜"


def test_no_money_anywhere():
    """金額計算功能已移除：工具、戰報、季節平替都不再出現價格"""
    from app.agent.chat_tools import TOOLS
    from app.recommend.optimize import cook_report, seasonal_suggestion
    from app.recommend.recipes import find_by_title
    assert "estimate_meal_cost" not in {t.name for t in TOOLS}
    rec = find_by_title("麻婆豆腐")[0]
    report = cook_report(rec, ["豆腐"], [])
    assert "NT$" not in report["cheer"] and "saved_yuan" not in report
    assert report["cheer"].startswith("「麻婆豆腐」完成了")
    tips = seasonal_suggestion([{"name": "西瓜"}], month=1)
    assert tips and "价格" not in tips[0]["hint"] and "price_per_jin" not in tips[0]



def _fake_parse(monkeypatch):
    import app.recommend.engine as engine
    monkeypatch.setattr(engine, "_parse_input", lambda text: {
        "is_cooking_related": True, "available": [{"name": "西红柿", "amount": 2, "unit": "个"}],
        "seasonings": [], "appliances": [], "restrictions": [], "time_limit_minutes": None})


def test_recommend_from_fridge_does_not_double_stock(monkeypatch):
    """「用冰箱的食材推薦」時，文字裡列的是冰箱原本就有的東西，不能再存回冰箱一次"""
    from app.kitchen.fridge import add_item, clear, get_fridge
    from app.recommend.graph import run_graph
    _fake_parse(monkeypatch)
    uid = 90001
    clear(uid)
    add_item(uid, "西红柿", 2, "个")
    run_graph("請用我冰箱裡的現有食材推薦食譜：番茄2顆", user_id=uid, save_to_fridge=False)
    assert [float(i["amount"]) for i in get_fridge(uid)] == [2.0]
    run_graph("我有番茄2顆", user_id=uid)                      # 使用者自己說「我有」→ 照舊記進冰箱
    assert [float(i["amount"]) for i in get_fridge(uid)] == [4.0]


def test_recommend_api_passes_save_flag(client, monkeypatch):
    import app.recommend.graph as graph
    got = {}
    monkeypatch.setattr(graph, "run_graph", lambda *a, **k: got.update(k) or {"status": "success", "matched_recipes": []})
    client.post("/api/recommend", json={"text": "用冰箱的食材", "save_to_fridge": False, "use_fridge": False})
    assert got["save_to_fridge"] is False
    assert got["use_fridge"] is False
    client.post("/api/recommend", json={"text": "我有番茄"})
    assert got["save_to_fridge"] is True
    assert got["use_fridge"] is True


def test_recipe_sync_updates_existing_row(monkeypatch):
    from app.recommend import recipes
    from app.core.auth import _connect, _lock, init_db

    recipe = recipes._load_from_files()[0]
    original_title = recipe["title"]
    monkeypatch.setattr(recipes, "_load_from_files", lambda: [recipe])
    recipes._cache = None
    init_db()
    try:
        recipes._migrate_to_db()
        recipe["title"] = original_title + "更新"
        recipes._migrate_to_db()
        with _lock, _connect() as conn:
            row = conn.execute("SELECT title FROM recipes WHERE id = ?", (recipe["id"],)).fetchone()
        assert row[0] == recipe["title"]
    finally:
        recipes._cache = None
        recipe["title"] = original_title


def test_rag_index_checks_source_digest(tmp_path, monkeypatch):
    from app.retrieval import rag

    recipes_dir = tmp_path / "data" / "recipes"
    knowledge_dir = tmp_path / "data" / "kitchen_knowledge"
    recipes_dir.mkdir(parents=True)
    knowledge_dir.mkdir()
    substitutions = tmp_path / "data" / "substitutions.json"
    substitutions.write_text("{}", encoding="utf-8")
    recipe_file = recipes_dir / "recipe_1.json"
    recipe_file.write_text('{"title":"菜色"}', encoding="utf-8")
    monkeypatch.setattr(rag, "ROOT", tmp_path)
    expected = rag._source_digest()

    import json

    import numpy as np
    index_dir = tmp_path / "data" / "rag_index"
    index_dir.mkdir(parents=True)
    np.save(index_dir / "vectors.npy", np.zeros((1, 4), dtype=np.float32))
    (index_dir / "meta.json").write_text(json.dumps({"source_digest": expected, "ids": ["r_1"]}), encoding="utf-8")
    assert rag.is_index_current()
    recipe_file.write_text('{"title":"更新菜色"}', encoding="utf-8")
    assert not rag.is_index_current()


def test_postgres_sql_translation():
    from app.core.auth import _prepare_postgres_sql

    assert _prepare_postgres_sql("CREATE TABLE test (id INTEGER PRIMARY KEY AUTOINCREMENT)") == (
        "CREATE TABLE test (id BIGSERIAL PRIMARY KEY)")
    assert _prepare_postgres_sql("INSERT OR IGNORE INTO test (id) VALUES (?)") == (
        "INSERT INTO test (id) VALUES (%s) ON CONFLICT DO NOTHING")
