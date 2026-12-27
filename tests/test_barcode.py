"""扫条码进冰箱：条码校验、商品名 → 食材、查询顺序（自己确认过的 → 快取 → Open Food Facts）"""
import pytest

from app.intake import barcode
from app.core.auth import init_db

MILK = {"product_name_zh": "光泉 鮮乳", "brands": "光泉", "quantity": "936 ml",
        "categories_tags": ["en:dairies", "en:milks"]}


@pytest.fixture
def off(monkeypatch):
    """假的 Open Food Facts：dict 里有的条码回传商品，其余查不到；记录查了哪些"""
    products, calls = {}, []

    def fake(code):
        calls.append(code)
        return products.get(code)

    monkeypatch.setattr(barcode, "_fetch_off", fake)
    init_db()
    with barcode._lock, barcode._connect() as conn:
        conn.execute("DELETE FROM barcode_products")
        conn.execute("DELETE FROM user_barcodes")
    return products, calls


def test_normalize_code():
    assert barcode.normalize_code("4710018000102") == "4710018000102"
    assert barcode.normalize_code(" 4710-0180-00102 ") == "4710018000102"
    assert barcode.normalize_code("012345678905") == "0012345678905"     # UPC-A 补成 13 码
    assert barcode.normalize_code("04252614") == "0042100005264"         # UPC-E 展开
    assert barcode.normalize_code("4710018000103") is None               # 校验码错
    assert barcode.normalize_code("12345") is None


def test_guess_ingredient():
    assert barcode.guess_ingredient("光泉 鮮乳 936ml") == "牛奶"
    assert barcode.guess_ingredient("洗選蛋 10入") == "鸡蛋"
    assert barcode.guess_ingredient("統一 番茄醬") == "番茄酱"            # 长词优先，不是「番茄」
    assert barcode.guess_ingredient("米果") is None                       # 单字不当食材
    assert barcode.guess_ingredient("Tofu", ["en:tofu"]) == "豆腐"        # 名字没有就看分类


def test_lookup_found_and_cached(off):
    products, calls = off
    products["4710088000002"] = MILK
    r = barcode.lookup(1, "4710088000002")
    assert r["found"] and r["name"] == "牛奶" and r["amount"] == 936 and r["unit"] == "ml"
    assert r["product"] == "鲜乳" and r["source"] == "openfoodfacts" and r["shelf_days"] > 0
    assert barcode.lookup(2, "4710088000002")["source"] == "cache"
    assert calls == ["4710088000002"]


def test_lookup_unknown_then_remember(off):
    _, calls = off
    r = barcode.lookup(1, "4711271000014")
    assert not r["found"] and r["message"]
    barcode.lookup(1, "4711271000014")
    assert calls == ["4711271000014"]          # 查不到也短期快取
    assert barcode.remember(1, "4711271000014", "豆花", 2, "盒")
    r = barcode.lookup(1, "4711271000014")
    assert r["found"] and r["source"] == "mine" and (r["name"], r["amount"], r["unit"]) == ("豆花", 2, "盒")
    assert not barcode.lookup(2, "4711271000014")["found"]   # 只记在自己的帐号


def test_remember_without_amount_keeps_package_size(off):
    products, _ = off
    products["4710088000002"] = MILK
    barcode.lookup(1, "4710088000002")
    barcode.remember(1, "4710088000002", "鲜奶")
    r = barcode.lookup(1, "4710088000002")
    assert (r["name"], r["amount"], r["unit"]) == ("鲜奶", 936, "ml")


def test_lookup_offline_not_cached(off, monkeypatch):
    monkeypatch.setattr(barcode, "_fetch_off", lambda code: (_ for _ in ()).throw(OSError("offline")))
    assert not barcode.lookup(1, "4710088000002")["found"]
    monkeypatch.setattr(barcode, "_fetch_off", lambda code: MILK)
    assert barcode.lookup(1, "4710088000002")["found"]


def test_api_lookup_and_remember(client, off):
    products, _ = off
    products["4710088000002"] = MILK
    r = client.post("/api/barcode/lookup", json={"code": "4710088000002"}).json()
    assert r["name"] == "牛奶" and r["product"] == "鮮乳"                 # 回应转台湾繁体
    assert client.post("/api/barcode/lookup", json={"code": "123"}).status_code == 400
    r = client.post("/api/barcode/remember",
                    json={"items": [{"code": "4711271000014", "name": "高麗菜", "amount": 1, "unit": "顆"}]}).json()
    assert r["saved"] == 1
    r = client.post("/api/barcode/lookup", json={"code": "4711271000014"}).json()
    assert r["found"] and r["name"] == "高麗菜"                           # 存内部名、显示台湾用语
