"""台湾在地化：用语转换与 API 边界转换"""
import pytest

from app.core.locale_tw import normalize_appliance, to_display, to_internal


@pytest.mark.parametrize("internal, display", [
    ("西红柿炒鸡蛋", "番茄炒雞蛋"),
    ("土豆丝", "馬鈴薯絲"),
    ("水淀粉勾芡", "太白粉水勾芡"),
    ("玉米淀粉", "玉米粉"),
    ("生抽、料酒、鸡精", "醬油、米酒、雞粉"),
    ("淡奶油和黄油", "鮮奶油和奶油"),
    ("燃气灶", "瓦斯爐"),
    ("猪肉末", "豬絞肉"),
    ("小黄瓜", "小黃瓜"),
    ("挤干水分，加干辣椒", "擠乾水分，加乾辣椒"),   # OpenCC 会误转成「幹」
    ("豆腐干", "豆干"),
    ("猪里脊肉", "豬里肌肉"),
    ("面片汤", "麵片湯"),
    ("南豆腐", "嫩豆腐"),
])
def test_display_and_round_trip(internal, display):
    assert to_display(internal) == display
    # 显示名送回后端要能还原成内部名（冰箱删除、购物清单都靠这个）
    assert to_display(to_internal(display)) == display


def test_taiwan_input_terms():
    assert to_internal("高麗菜") == "卷心菜"
    assert to_internal("馬鈴薯") == "土豆"
    assert to_internal("鮮奶油") == "淡奶油"
    assert to_internal("奶油") == "黄油"   # 台湾的奶油 = butter
    assert normalize_appliance("電鍋") == "电饭煲"
    assert normalize_appliance("氣炸鍋") == "空气炸锅"


def test_aliases_cover_taiwan_terms():
    from app.recommend.nutrition import ALIASES
    assert ALIASES["高丽菜"] == "卷心菜"
    assert ALIASES["绞肉"] == "肉末"
    assert ALIASES["奶油"] == "黄油"


def test_non_cjk_untouched():
    assert to_display("recipe_123") == "recipe_123"
    assert to_internal("") == ""


def test_api_boundary_round_trip(client):
    # 台湾用语进 → 内部名存 → 台湾用语出
    r = client.post("/api/fridge/items", json={"name": "馬鈴薯", "amount": "3", "unit": "顆"})
    assert r.status_code == 200
    names = [i["name"] for i in client.get("/api/fridge").json()["items"]]
    assert "馬鈴薯" in names
    # 用显示名删除
    r = client.request("DELETE", "/api/fridge/items", json={"name": "馬鈴薯"})
    assert "馬鈴薯" not in [i["name"] for i in r.json()["items"]]


def test_query_string_converted(client):
    r = client.get("/api/rescue", params={"problem": "湯太鹹了"})
    res = r.json()["results"][0]
    assert res["problem"] == "鹹了"           # 输出为繁体
    assert any("馬鈴薯" in f for f in res["fixes"])  # 土豆 → 馬鈴薯

