"""扫条码进冰箱：商品条码（EAN-13 / EAN-8 / UPC）→ 食材名、数量、保存天数

查询顺序：
1. 使用者自己确认过的对应（user_barcodes）：查不到的商品填过一次名字，下次扫就认得
2. 本地快取（barcode_products）：Open Food Facts 查过的结果，找到的存 30 天、查不到的存 1 天
3. Open Food Facts（免费、免 Key 的开放商品资料库）：台湾商品收录不全，查不到时由使用者在清单上补名字

商品名 → 食材名：在营养表/别名表的食材词库里找商品名包含的最长食材词（「光泉 鲜乳 936ml」→ 牛奶），
找不到再看商品分类，都没有就用商品名本身；前端清单上都能改，确认后才写进冰箱
"""
import json
import logging
import os
import re
import time
import urllib.error
import urllib.request
from functools import lru_cache

from app.core.auth import _connect, _lock
from app.intake.sanitize import sanitize_ingredient

OFF_URL = os.getenv("BARCODE_OFF_URL", "https://world.openfoodfacts.org/api/v2/product/{code}.json")
OFF_FIELDS = ("product_name,product_name_zh,generic_name,generic_name_zh,brands,"
              "quantity,product_quantity,product_quantity_unit,categories_tags")
# Open Food Facts 要求带可辨识的 User-Agent
USER_AGENT = "CookingAgent/0.2 (fridge barcode lookup)"
FOUND_TTL = 30 * 86400
MISS_TTL = 86400

# 包装上常见、但词库没收的说法（简体，经 to_internal 之后的形式）
PACKAGE_ALIASES = {
    "鲜乳": "牛奶", "保久乳": "牛奶", "全脂乳": "牛奶", "低脂乳": "牛奶", "脱脂乳": "牛奶",
    "洗选蛋": "鸡蛋", "鲜蛋": "鸡蛋", "优格": "酸奶", "优酪乳": "酸奶", "发酵乳": "酸奶",
    "板豆腐": "豆腐", "嫩豆腐": "豆腐", "鸡蛋豆腐": "豆腐",
}

# Open Food Facts 分类标签 → 食材（商品名里找不到食材词时才用）
CATEGORY_INGREDIENTS = {
    "en:chicken-eggs": "鸡蛋", "en:eggs": "鸡蛋",
    "en:milks": "牛奶", "en:soy-milks": "豆浆", "en:yogurts": "酸奶",
    "en:tofu": "豆腐", "en:butters": "黄油", "en:cheeses": "奶酪",
    "en:soy-sauces": "酱油", "en:rices": "大米", "en:noodles": "面条", "en:pastas": "面条",
}

_QTY_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(kg|g|ml|l|公斤|千克|公克|克|毫升|公升|升)\b", re.I)
_COUNT_RE = re.compile(r"(\d+)\s*(入|个|颗|枚|pcs|pieces)", re.I)


# ---------- 条码格式 ----------

def _check_digit_ok(code: str) -> bool:
    """GTIN 校验码（EAN-8 / UPC-A / EAN-13 / GTIN-14 同一套 mod 10）"""
    digits = [int(c) for c in code]
    total = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(digits[:-1])))
    return (10 - total % 10) % 10 == digits[-1]


def _expand_upce(code: str) -> str | None:
    """UPC-E（8 码，0 或 1 开头）→ UPC-A（12 码）"""
    if code[0] not in "01":
        return None
    d = code[1:7]
    last = d[5]
    if last in "012":
        body = d[0:2] + last + "0000" + d[2:5]
    elif last == "3":
        body = d[0:3] + "00000" + d[3:5]
    elif last == "4":
        body = d[0:4] + "00000" + d[4]
    else:
        body = d[0:5] + "0000" + last
    upca = code[0] + body + code[7]
    return upca if _check_digit_ok(upca) else None


def normalize_code(raw: str) -> str | None:
    """清洗并校验条码，回传标准形式（UPC-A 补成 13 码）；不是合法的商品条码回传 None"""
    code = re.sub(r"\D", "", str(raw or ""))
    if len(code) == 8:
        if _check_digit_ok(code):
            return code
        upca = _expand_upce(code)
        return "0" + upca if upca else None
    if len(code) not in (12, 13, 14) or not _check_digit_ok(code):
        return None
    if len(code) == 12:
        return "0" + code
    if len(code) == 14 and code.startswith("0"):
        return code[1:]
    return code


# ---------- 商品名 → 食材 ----------

@lru_cache(maxsize=1)
def _vocabulary() -> dict[str, str]:
    """食材词 → 标准名（营养表的食材 + 别名表 + 包装用语）"""
    from app.recommend.nutrition import ALIASES, _load
    vocab = {k: k for k in _load() if not k.startswith("_")}
    vocab.update(ALIASES)
    vocab.update(PACKAGE_ALIASES)
    return vocab


def guess_ingredient(product_name: str, categories: list[str] | None = None) -> str | None:
    """商品名里最长的食材词（至少两个字，避免「米果」被当成米）；找不到再看分类标签"""
    from app.core.locale_tw import to_internal
    text = to_internal(product_name or "")
    vocab = _vocabulary()
    best = ""
    for i in range(len(text)):
        for j in range(len(text), i + max(1, len(best)), -1):
            w = text[i:j]
            if len(w) >= 2 and w in vocab:
                best = w
                break
    if best:
        return vocab[best]
    if text in vocab:   # 整个商品名就是一个字（「蒜」）
        return vocab[text]
    for tag in categories or []:
        if tag in CATEGORY_INGREDIENTS:
            return CATEGORY_INGREDIENTS[tag]
    return None


def _parse_quantity(p: dict) -> tuple[float, str]:
    """包装容量：product_quantity + 单位优先，否则从 quantity 文字解析；都没有就 1 份"""
    try:
        amount = float(p.get("product_quantity") or 0)
    except (TypeError, ValueError):
        amount = 0
    unit = str(p.get("product_quantity_unit") or "").strip()
    if amount > 0 and unit:
        _, amt, u = sanitize_ingredient("x", amount, unit)
        return amt, u
    qty = str(p.get("quantity") or "")
    m = _QTY_RE.search(qty)
    if m:
        _, amt, u = sanitize_ingredient("x", m.group(1), m.group(2))
        return amt, u
    m = _COUNT_RE.search(qty)
    if m:
        return float(m.group(1)), "个"
    return 1.0, "份"


def _pick_name(p: dict) -> str:
    """优先中文商品名；去掉开头重复的品牌（剩下的不能是空的）"""
    has_cjk = re.compile(r"[一-鿿]")
    candidates = [p.get("product_name_zh"), p.get("product_name"), p.get("generic_name_zh"), p.get("generic_name")]
    candidates = [str(c).strip() for c in candidates if c and str(c).strip()]
    if not candidates:
        return ""
    name = next((c for c in candidates if has_cjk.search(c)), candidates[0])
    for brand in str(p.get("brands") or "").split(","):
        brand = brand.strip()
        if brand and name.startswith(brand) and name[len(brand):].strip():
            name = name[len(brand):].strip()
            break
    return name


def product_to_item(p: dict) -> dict | None:
    """Open Food Facts 商品 → {name, product, amount, unit}（内部简体名）"""
    from app.core.locale_tw import to_internal
    product = _pick_name(p)
    if not product:
        return None
    ingredient = guess_ingredient(product, p.get("categories_tags"))
    name, _, _ = sanitize_ingredient(ingredient or to_internal(product))
    amount, unit = _parse_quantity(p)
    return {"name": name, "product": to_internal(product), "amount": amount, "unit": unit}


# ---------- Open Food Facts + 快取 ----------

def _fetch_off(code: str) -> dict | None:
    """查 Open Food Facts：找到回传 product dict，没收录回传 None；连线失败抛例外"""
    url = OFF_URL.format(code=code) + "?fields=" + OFF_FIELDS
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:   # v2 查不到商品回 404 + status 0
            return None
        raise
    if data.get("status") != 1:
        return None
    return data.get("product") or None


def _cached(code: str) -> tuple[bool, dict | None]:
    """(有没有有效快取, 快取的商品)"""
    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT found, product_name, ingredient, amount, unit, fetched_at FROM barcode_products WHERE code = ?",
            (code,)).fetchone()
    if row is None:
        return False, None
    ttl = FOUND_TTL if row["found"] else MISS_TTL
    if time.time() - row["fetched_at"] > ttl:
        return False, None
    if not row["found"]:
        return True, None
    return True, {"name": row["ingredient"], "product": row["product_name"],
                  "amount": row["amount"], "unit": row["unit"]}


def _store(code: str, item: dict | None) -> None:
    with _lock, _connect() as conn:
        conn.execute(
            "INSERT INTO barcode_products "
            "(code, found, product_name, ingredient, amount, unit, fetched_at) VALUES (?,?,?,?,?,?,?) "
            "ON CONFLICT(code) DO UPDATE SET found=excluded.found, product_name=excluded.product_name, "
            "ingredient=excluded.ingredient, amount=excluded.amount, unit=excluded.unit, "
            "fetched_at=excluded.fetched_at",
            (code, 1 if item else 0, (item or {}).get("product", ""), (item or {}).get("name", ""),
             (item or {}).get("amount", 1), (item or {}).get("unit", "份"), time.time()))


def _user_mapping(user_id: int, code: str) -> dict | None:
    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT ingredient, amount, unit FROM user_barcodes WHERE user_id = ? AND code = ?",
            (user_id, code)).fetchone()
    if row is None:
        return None
    return {"name": row["ingredient"], "amount": row["amount"], "unit": row["unit"]}


def lookup(user_id: int, raw_code: str) -> dict:
    """条码 → {code, found, name, amount, unit, shelf_days, product?, source}；查不到 found=False 附 message"""
    from app.kitchen.fridge import default_shelf_days
    code = normalize_code(raw_code)
    if code is None:
        raise ValueError("不是有效的商品條碼")

    mine = _user_mapping(user_id, code)
    if mine:
        # 自己取的名字 + 包装容量（自己没存容量时用资料库的）
        _, cached = _cached(code)
        if mine["amount"] is None:
            mine["amount"] = (cached or {}).get("amount", 1)
            mine["unit"] = mine["unit"] or (cached or {}).get("unit", "份")
        item, source = {**mine, "product": (cached or {}).get("product", "")}, "mine"
    else:
        hit, item = _cached(code)
        source = "cache"
        if not hit:
            try:
                p = _fetch_off(code)
            except Exception as e:  # noqa: BLE001 — 连不上就让使用者自己填，不快取
                logging.getLogger("uvicorn").warning("Open Food Facts 查询失败 %s：%s", code, e)
                return {"code": code, "found": False,
                        "message": "條碼資料庫暫時連不上，先填上名稱就好"}
            item = product_to_item(p) if p else None
            _store(code, item)
            source = "openfoodfacts"
    if not item:
        return {"code": code, "found": False,
                "message": "資料庫裡沒有這個商品，填上名稱後下次掃就會記得"}
    return {"code": code, "found": True, "source": source, "name": item["name"],
            "product": item.get("product") or "", "amount": item["amount"], "unit": item["unit"],
            "shelf_days": default_shelf_days(item["name"])}


def remember(user_id: int, code: str, name: str, amount: float | None = None, unit: str = "") -> bool:
    """记住使用者确认过的「条码 → 食材」；amount=None 表示不确定一包多少（沿用资料库的）"""
    code = normalize_code(code)
    name, _, unit = sanitize_ingredient(name, "", unit)
    if code is None or name == "未知食材":
        return False
    with _lock, _connect() as conn:
        conn.execute(
            "INSERT INTO user_barcodes (user_id, code, ingredient, amount, unit, updated_at) "
            "VALUES (?,?,?,?,?,?) ON CONFLICT(user_id, code) DO UPDATE SET "
            "ingredient=excluded.ingredient, amount=excluded.amount, unit=excluded.unit, updated_at=excluded.updated_at",
            (user_id, code, name, amount if amount and amount > 0 else None,
             unit if amount and amount > 0 else "", time.time()))
    return True
