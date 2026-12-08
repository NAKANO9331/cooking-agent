"""餐别（时段）：早餐 / 午餐 / 晚餐 / 宵夜

使用者可以指定这一餐是哪一餐（前端的时段选择、或对话里说「做个宵夜」），没指定时由当下时段推定。
每个餐别有自己的推荐规则，套在规则引擎的候选结果上重新排序：
- 时间上限（使用者没说时间时才套用）
- 热量：每人份超过上限扣分、在上限内加分
- 偏好菜型（宵夜偏汤面粥蛋豆腐、早餐偏蛋粥面饼）加分；不合时段的菜（宵夜的红烧卤炸烤、烘焙甜点）排除
- 宵夜「只用冰箱现有食材」：晚上不出门买菜，缺主料的重罚
菜谱资料是简体标准名，关键词也用简体比对。
"""
from __future__ import annotations

MEALS: dict[str, dict] = {
    "breakfast": {
        "label": "早餐", "time": 15, "kcal": 550,
        "prefer": ["蛋", "粥", "面", "饼", "豆浆", "牛奶", "吐司", "面包", "三明治", "包子", "馒头", "燕麦", "粉"],
        "avoid": ["红烧", "卤", "炖", "炸", "扣肉", "焖", "干锅", "烤"],
        "avoid_tags": ["烘焙", "西点", "西式甜点", "甜品", "糕点"],
        "no_shopping": False,
        "hint": "早餐：15 分鐘內、簡單好入口",
    },
    "lunch": {
        "label": "午餐", "time": 30, "kcal": None,
        "prefer": ["饭", "面", "盖浇", "粉", "饺"],
        "avoid": [], "avoid_tags": ["西式甜点", "甜品", "糕点"],
        "no_shopping": False,
        "hint": "午餐：30 分鐘內、吃得飽",
    },
    "dinner": {
        "label": "晚餐", "time": None, "kcal": None,
        "prefer": [], "avoid": [], "avoid_tags": ["西式甜点", "甜品", "糕点"],
        "no_shopping": False,
        "hint": "晚餐：正常安排一餐",
    },
    "late_night": {
        "label": "宵夜", "time": 20, "kcal": 450,
        "prefer": ["汤", "粥", "面", "蛋", "豆腐", "青菜", "饺", "馄饨", "米粉", "粉丝", "羹"],
        "avoid": ["红烧", "卤", "炸", "烤", "扣肉", "焖", "干锅", "麻辣", "东坡"],
        "avoid_tags": ["烘焙", "西点", "西式甜点", "甜品", "糕点", "西式烘焙"],
        "no_shopping": True,
        "hint": "宵夜：20 分鐘內、清淡少量、只用冰箱現有的食材",
    },
}

_ALIASES = {
    "breakfast": ["breakfast", "morning", "早餐", "早饭", "早飯", "早点", "早點", "早上"],
    "lunch": ["lunch", "noon", "午餐", "午饭", "午飯", "中餐", "中午", "便当", "便當"],
    "dinner": ["dinner", "supper", "evening", "晚餐", "晚饭", "晚飯", "晚上"],
    "late_night": ["late_night", "late-night", "latenight", "midnight", "snack", "宵夜", "消夜", "夜宵", "深夜", "半夜"],
}

# envtools.get_time_context 的时段 → 餐别
_PERIOD_TO_MEAL = {"早晨": "breakfast", "中午": "lunch", "下午": "dinner", "晚上": "dinner",
                   "夜间": "late_night", "深夜": "late_night"}


def normalize_meal(value) -> str | None:
    """把各种写法（宵夜／消夜／late_night／早餐…）转成内部键；认不得就回 None"""
    if not value:
        return None
    v = str(value).strip().lower()
    if v in MEALS:
        return v
    for key, words in _ALIASES.items():
        if any(w in v for w in words):
            return key
    return None


def meal_from_period(period: str) -> str:
    return _PERIOD_TO_MEAL.get(period or "", "dinner")


def meal_label(meal: str | None) -> str:
    return MEALS[meal]["label"] if meal in MEALS else ""


def meal_time_limit(meal: str | None) -> int | None:
    return MEALS[meal]["time"] if meal in MEALS else None


def _per_serving_kcal(recipe: dict) -> float:
    servings = recipe.get("servings") or 2
    try:
        servings = max(1, int(servings))
    except (TypeError, ValueError):
        servings = 2
    return (recipe.get("calories_kcal") or 0) / servings


def _unsuitable(recipe: dict, prof: dict) -> bool:
    title = recipe.get("title", "")
    tags = set(recipe.get("tags") or []) | {recipe.get("cuisine", "")}
    if any(w in title for w in prof["avoid"]):
        return True
    if tags & set(prof["avoid_tags"]):
        return True
    # 商用大批量配方（一次做十几人份）不适合早餐、宵夜
    return bool(recipe.get("_bulk")) and prof["label"] in ("早餐", "宵夜")


def apply_meal(matches: list[dict], meal: str | None) -> list[dict]:
    """依餐别重新计分、排序。不合时段的菜放到最后（候选不够时仍可补位），不直接丢掉"""
    prof = MEALS.get(meal or "")
    if not prof:
        return matches
    good, bad = [], []
    for m in matches:
        r = m["recipe"]
        s = m.get("score", 0)
        kcal = _per_serving_kcal(r)
        if prof["kcal"] and kcal:
            s += 12 if kcal <= prof["kcal"] else -min(30, (kcal - prof["kcal"]) / 20)
        if prof["prefer"] and any(w in r.get("title", "") for w in prof["prefer"]):
            s += 15
        if prof["no_shopping"]:
            s -= 40 * len(m.get("missing") or [])
        item = {**m, "score": round(s, 1), "_meal": meal}
        (bad if _unsuitable(r, prof) else good).append(item)
    key = lambda x: (-x["score"], (x["recipe"].get("prep_time_minutes") or 0) + (x["recipe"].get("cook_time_minutes") or 0))
    good.sort(key=key)
    bad.sort(key=key)
    return good + bad
