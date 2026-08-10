"""营养查询模块：基于《中国食物成分表》风格数据
- lookup(name)：按名称查询（支持别名/模糊）
- estimate(ingredients)：按食材估算整道菜营养
"""
import json
import re
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "nutrition" / "food_nutrition.json"

# 别名表（口语句式 → 标准名）
ALIASES = {
    "西红柿": "西红柿", "番茄": "西红柿", "圣女果": "西红柿",
    "土豆": "土豆", "马铃薯": "土豆", "洋芋": "土豆",
    "鸡蛋": "鸡蛋", "笨鸡蛋": "鸡蛋", "土鸡蛋": "鸡蛋",
    "猪肉": "猪肉", "五花肉": "猪五花", "里脊": "猪里脊", "瘦肉": "猪里脊",
    "猪肉末": "猪里脊", "肉末": "猪里脊", "肉馅": "猪里脊", "猪肉馅": "猪里脊",
    "牛肉": "牛肉", "牛腩": "牛腩",
    "鸡胸": "鸡胸肉", "鸡胸肉": "鸡胸肉",
    "豆腐": "豆腐", "嫩豆腐": "豆腐", "老豆腐": "豆腐干",
    "青椒": "青椒", "柿子椒": "青椒", "灯笼椒": "青椒",
    "白菜": "白菜", "大白菜": "白菜", "娃娃菜": "娃娃菜",
    "红薯": "红薯", "地瓜": "红薯", "番薯": "红薯",
    "玉米": "玉米", "苞米": "玉米",
    "葱": "小葱", "小葱": "小葱", "大葱": "大葱",
    "蒜": "大蒜", "大蒜": "大蒜",
    "姜": "生姜", "生姜": "生姜",
    "油": "食用油", "食用油": "食用油", "花生油": "食用油", "菜籽油": "食用油",
    "盐": "盐", "食用盐": "盐",
    "糖": "白糖", "白糖": "白糖",
    "生抽": "酱油", "酱油": "酱油", "老抽": "老抽",
    "淀粉": "淀粉", "生粉": "淀粉", "玉米淀粉": "淀粉",
    "虾": "虾", "基围虾": "基围虾", "海虾": "虾",
    "香油": "食用油", "芝麻油": "食用油",
}

_cache: dict | None = None


def _load() -> dict:
    global _cache
    if _cache is None:
        _cache = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return _cache


def lookup(name: str) -> dict | None:
    """按名称查询营养数据（每100g）。支持别名和子串匹配。"""
    data = _load()
    if not name:
        return None
    name = name.strip()
    # 1. 别名表
    canonical = ALIASES.get(name)
    if canonical and canonical in data:
        return data[canonical]
    # 2. 精确
    if name in data:
        return data[name]
    # 3. 子串匹配（"西红柿2个"、"鸡胸肉丁"等）
    for key in data:
        if key in name or name in key:
            return data[key]
    return None


# 常见单位 → 克 的粗略换算（用于估算）
UNIT_TO_GRAM = {
    "g": 1, "克": 1, "ml": 1, "毫升": 1,  # 水状调料近似 1:1
    "kg": 1000, "千克": 1000, "斤": 500,
    "两": 50, "个": 80, "只": 100, "根": 80, "颗": 20,
    "勺": 15, "汤匙": 15, "茶匙": 5, "碗": 250, "杯": 240,
    "瓣": 5, "片": 5, "块": 100, "把": 100, "扎": 200,
}


def estimate(ingredients: list[dict]) -> dict:
    """估算一组食材的总营养。ingredients: [{"name","amount","unit"}, ...]
    返回 {kcal, protein_g, carbs_g, fat_g, detail: [{name, kcal}]}
    找不到的食材计入 unknown。
    """
    total = {"kcal": 0.0, "protein_g": 0.0, "fat_g": 0.0, "carbs_g": 0.0}
    detail = []
    unknown = []
    for item in ingredients:
        name = str(item.get("name", "")).strip()
        try:
            amount = float(item.get("amount", 0))
        except (TypeError, ValueError):
            amount = 0.0
        unit = str(item.get("unit", "g")).strip()
        grams = amount * UNIT_TO_GRAM.get(unit, 1)
        if grams <= 0:
            continue
        nut = lookup(name)
        if nut is None:
            unknown.append(name)
            continue
        ratio = grams / 100.0
        kcal = round(nut["kcal"] * ratio, 1)
        total["kcal"] += kcal
        total["protein_g"] += round(nut["protein_g"] * ratio, 1)
        total["fat_g"] += round(nut["fat_g"] * ratio, 1)
        total["carbs_g"] += round(nut["carbs_g"] * ratio, 1)
        detail.append({"name": name, "kcal": kcal})
    return {
        "kcal": round(total["kcal"]),
        "protein_g": round(total["protein_g"], 1),
        "fat_g": round(total["fat_g"], 1),
        "carbs_g": round(total["carbs_g"], 1),
        "detail": detail,
        "unknown": unknown,
    }


if __name__ == "__main__":
    print(lookup("西红柿"))
    print(lookup("番茄"))
    print(estimate([{"name": "西红柿", "amount": "200", "unit": "g"},
                    {"name": "鸡蛋", "amount": "2", "unit": "个"},
                    {"name": "食用油", "amount": "15", "unit": "ml"}]))
