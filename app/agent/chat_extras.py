"""对话机器人的互动细节（规则式，不额外呼叫模型、不增加延迟与费用）

- TOOL_STATUS：串流时显示「正在做什么」（查食谱中…、翻知识库中…）
- follow_ups：依本轮的工具卡片给 2–3 个「接下来可以问」的快捷回覆
- greeting：打开对话时的主动问候：依时段、天气、快过期的食材给开场白与建议问题

文字直接写台湾用语；菜名来自内部资料（简体），对外输出前由 API 边界（或串流端点）转台湾用语。
"""
import time

TOOL_STATUS = {
    "recommend_recipes": "幫你挑菜中…",
    "find_recipe": "查食譜中…",
    "get_recipe_steps": "整理步驟中…",
    "search_cooking_knowledge": "翻廚藝知識中…",
    "rescue_dish": "想救援辦法中…",
    "find_substitute": "找替代食材中…",
    "view_fridge": "看冰箱中…",
    "update_fridge": "更新冰箱中…",
    "mark_dish_cooked": "扣庫存中…",
    "undo_last_action": "撤銷中…",
    "update_preferences": "記下你的偏好…",
    "make_shopping_list": "列購物清單中…",
    "offer_choices": "整理選項中…",
}
DEFAULT_STATUS = "想一下…"
MAX_FOLLOW_UPS = 3


def tool_status(name: str) -> str:
    return TOOL_STATUS.get(name, DEFAULT_STATUS)


def _missing(recipe: dict) -> list[str]:
    return [i["name"] for i in recipe.get("ingredients_used", []) if not i.get("is_existing")]


def _for_recipes(data: dict) -> list[str]:
    """推荐结果下方已经有「就做 X」「换一组」按钮（前端），这里只给按钮没涵盖的"""
    recipes = data.get("matched_recipes") or []
    if not recipes:
        return ["換個食材再推薦", "冰箱裡的東西可以煮什麼？"]
    out = []
    if any(_missing(r) for r in recipes):
        out.append("幫我把缺的食材列成購物清單")
    out += ["有更快就能做好的嗎？", "有沒有清淡一點的？"]
    return out


def _for_detail(data: dict) -> list[str]:
    recipes = data.get("matched_recipes") or []
    if not recipes:
        return []
    r, out = recipes[0], []
    miss = _missing(r)
    if miss:
        out += [f"沒有{miss[0]}可以用什麼代替？", "幫我列購物清單"]
    out += ["做這道有什麼要注意的？", "再推薦一道配菜"]
    return out


def _for_substitute(data: dict) -> list[str]:
    subs = data.get("substitutes") or []
    out = [f"用{subs[0]}代替，份量要怎麼調整？"] if subs else []
    return out + ["冰箱裡的東西可以煮什麼？"]


# 卡片类型 → 快捷回覆（前面的类型优先：一轮有多张卡片时，以最主要的那张为准）
_RULES = [
    ("recipes", _for_recipes),
    ("recipe_detail", _for_detail),
    ("shopping_list", lambda d: ["買好了，幫我放進冰箱", "還有別的推薦嗎？"]),
    ("cook_report", lambda d: ["冰箱還剩什麼？", "下一餐可以煮什麼？"]),
    ("fridge", lambda d: ["用冰箱的食材推薦幾道菜", "哪些食材快過期了？"] if d.get("items")
     else ["我手邊有番茄和雞蛋", "冰箱空了要買什麼比較好？"]),
    ("sources", lambda d: ["還有其他小技巧嗎？", "冰箱裡的東西可以煮什麼？"]),
    ("rescue", lambda d: ["下次怎麼避免？", "還有其他救法嗎？"]),
    ("substitute", _for_substitute),
]


def follow_ups(cards: list) -> list[str]:
    """本轮的工具卡片 → 快捷回覆。照片辨识的那一轮、出了选项按钮的那一轮不给"""
    by_type = {c.get("type"): c.get("data") for c in cards or [] if isinstance(c, dict)}
    if "vision" in by_type or "choices" in by_type:   # 照片要先确认清单；有选项按钮时不再给快捷回覆
        return []
    for card_type, rule in _RULES:
        if card_type in by_type and by_type[card_type] is not None:
            out: list[str] = []
            for s in rule(by_type[card_type]):
                if s not in out:
                    out.append(s)
            return out[:MAX_FOLLOW_UPS]
    return []


# ---------- 主动问候 ----------

_PERIOD = {   # get_time_context 的时段 → (招呼, 开场问题, 建议问题)
    "早晨": ("早安！", "早餐想吃點什麼？", "10 分鐘的快速早餐"),
    "中午": ("午安！", "午餐吃什麼呢？", "20 分鐘內的午餐"),
    "下午": ("午安！", "差不多可以想晚餐了，今天想煮什麼？", "今晚的晚餐吃什麼？"),
    "晚上": ("晚上好！", "今晚想煮什麼？", "簡單快速的晚餐"),
    "夜间": ("這麼晚還沒休息？", "肚子餓的話，來點簡單的宵夜？", "用冰箱剩下的食材做個宵夜"),
    "深夜": ("這麼晚還沒休息？", "肚子餓的話，來點簡單的宵夜？", "用冰箱剩下的食材做個宵夜"),
}
EXPIRING_DAYS = 2


def greeting(user_id: int, location: dict | None = None) -> dict:
    """打开对话时的开场白：{text, suggestions}。天气/资料读取失败都不影响（退回只看时段）"""
    from app.agent.chat import _env_context
    from app.kitchen.fridge import get_fridge
    env = _env_context(location)
    period = env.get("time", {}).get("period", "")
    hello, ask, meal_q = _PERIOD.get(period, ("嗨！", "今天想煮什麼？", "今天吃什麼？"))

    try:
        items = get_fridge(user_id)
    except Exception:  # noqa: BLE001
        items = []
    now = time.time()
    expiring = sorted((i for i in items if i.get("expire_at") and i["expire_at"] - now < EXPIRING_DAYS * 86400),
                      key=lambda i: i["expire_at"])
    names = [i["name"] for i in expiring[:3]]

    # 这几天做过的菜：问做得怎么样（跨对话记忆）
    try:
        from app.agent.chat_memory import ASK_ABOUT_DISH_DAYS, cooked_recently
        dish = next(iter(cooked_recently(user_id, days=ASK_ABOUT_DISH_DAYS, limit=1)), None)
    except Exception:  # noqa: BLE001
        dish = None

    suggestions: list[str] = []
    parts = [hello]
    if dish:
        when = "今天" if dish["days_ago"] == 0 else "昨天" if dish["days_ago"] == 1 else "前幾天"
        parts.append(f"{when}做的{dish['title']}還順利嗎？")
        suggestions += [f"{dish['title']}很好吃！", f"{dish['title']}有點失敗"]
    if names:
        parts.append(f"{'另外，' if dish else ''}冰箱裡的{'、'.join(names)}快過期了，"
                     f"要不要先把{'它' if len(names) == 1 else '它們'}用掉？")
        suggestions.insert(0, f"用快過期的{'、'.join(names)}煮一餐")
    elif dish:
        pass   # 已经问了做菜的事，不再加一句「今天想煮什么」
    elif items:
        parts.append(f"{ask}冰箱裡還有 {len(items)} 種食材，我可以幫你配菜。")
        suggestions.append("冰箱裡的東西可以煮什麼？")
    else:
        parts.append(f"{ask}跟我說說手邊有什麼食材，或直接拍一張冰箱照片給我。")
        suggestions.append("我有番茄 2 顆、雞蛋 3 顆")
    text = "".join(parts)
    suggestions.append(meal_q)

    try:
        temp = int((env.get("weather") or {}).get("temp_c") or 0) or None
    except (TypeError, ValueError):
        temp = None
    if temp is not None and temp >= 30:
        suggestions.append("天氣好熱，想吃清爽一點的")
    elif temp is not None and temp <= 16:
        suggestions.append("天冷了，想喝熱湯")
    suggestions += ["苦瓜怎麼處理才不苦？", "湯煮太鹹了怎麼辦"]
    return {"text": text, "suggestions": list(dict.fromkeys(suggestions))[:4]}
