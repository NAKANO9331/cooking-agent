"""伙食账本与成本精算（3.4）

- 食材均价表（data/prices.json，元/斤，可自定义）
- 菜谱成本：食材克数 → 成本；每道菜 + 人均（÷servings）
- 菜单成本：多菜汇总 + 建议
- 周开支统计：基于购物清单历史（消费侧估算）
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRICES_FILE = ROOT / "data" / "prices.json"

_prices: dict | None = None


def load_prices() -> dict:
    global _prices
    if _prices is None:
        try:
            _prices = json.loads(PRICES_FILE.read_text(encoding="utf-8"))
        except Exception:
            _prices = {}
    return _prices


def reload_prices() -> dict:
    global _prices
    _prices = None
    return load_prices()


def get_price(name: str) -> float | None:
    """食材单价（元/斤）。支持别名兜底（通过 nutrition 别名归一）"""
    prices = load_prices()
    if name in prices:
        return prices[name]
    # 别名兜底
    try:
        from app.nutrition import ALIASES
        canon = ALIASES.get(name)
        if canon and canon in prices:
            return prices[canon]
    except Exception:
        pass
    return None


def recipe_cost(recipe: dict) -> dict:
    """单菜成本精算：
    - 主食材成本（有价食材按克换算：1斤=500g）
    - 调料估算（少量，按 1-2 元/道 固定估算）
    - 每份成本（÷servings）
    """
    from app.nutrition import grams_of
    prices = load_prices()
    items = []
    total = 0.0
    missing_price = []
    # 兼容两种结构：原始菜谱(ingredients) / 推荐组装后(ingredients_used)
    ings = recipe.get("ingredients") or recipe.get("ingredients_used", [])
    for ing in ings:
        name = ing.get("name", "")
        try:
            amount = float(ing.get("amount", 0))
        except (TypeError, ValueError):
            continue
        grams = grams_of(name, amount, ing.get("unit", "g"))
        price_per_jin = get_price(name)
        if price_per_jin is None or grams <= 0:
            missing_price.append(name)
            continue
        cost = grams / 500.0 * price_per_jin
        items.append({"name": name, "amount": f"{amount}{ing.get('unit','g')}",
                      "cost_yuan": round(cost, 2), "price_per_jin": price_per_jin})
        total += cost
    # 调料估算：常见调料每道 1.5 元（油盐酱醋等均摊）
    seasoning_cost = round(min(3.0, 0.5 + 0.2 * len(recipe.get("seasonings", []))), 2)
    total += seasoning_cost
    servings = max(recipe.get("servings", 2), 1)
    return {
        "title": recipe.get("title", ""),
        "total_cost": round(total, 2),
        "per_serving": round(total / servings, 2),
        "servings": servings,
        "items": items,
        "seasoning_est": seasoning_cost,
        "missing_price": missing_price,
        "note": "均价参考菜市行情，可自定义" if missing_price else "",
    }


def menu_cost(recipes: list[dict]) -> dict:
    """多菜菜单成本汇总 + 控成本建议"""
    costs = [recipe_cost(r) for r in recipes]
    total = sum(c["total_cost"] for c in costs)
    n = len(costs)
    persons = max((c["servings"] for c in costs), default=2)
    return {
        "dishes": costs,
        "dish_count": n,
        "total_cost": round(total, 2),
        "per_person": round(total / persons, 2),
        "persons": persons,
        "suggestion": _cost_advice(total, persons),
    }


def _cost_advice(total: float, persons: int) -> str:
    per = total / max(persons, 1)
    if per <= 12:
        return "💰 很省的一餐！人均不到 12 元"
    if per <= 20:
        return "💰 人均适中（20 元内），家常水平"
    if per <= 35:
        return "💡 人均偏高，可考虑用豆腐/鸡蛋替代部分肉类降本"
    return "💡 人均超过 35 元，建议换成时令蔬菜+蛋豆类，成本立降"


def weekly_budget(user_id: int) -> dict:
    """周伙食开支统计：基于 shopping_lists 历史（近 7 天）"""
    import time
    from collections import defaultdict

    from app.auth import _connect, _lock
    week_ago = time.time() - 7 * 86400
    with _lock, _connect() as conn:
        try:
            rows = conn.execute(
                "SELECT merged_items_json, summary, created_at FROM shopping_lists "
                "WHERE user_id=? AND created_at >= ? ORDER BY created_at",
                (user_id, week_ago)).fetchall()
        except Exception:
            rows = []
    days = defaultdict(list)
    total_items = 0
    for merged_json, summary, ts in rows:
        day = time.strftime("%m-%d", time.localtime(ts))
        try:
            merged = json.loads(merged_json or "[]")
        except Exception:
            merged = []
        days[day].append(len(merged))
        total_items += len(merged)
    return {
        "days": [{"date": d, "lists": len(v), "items": sum(v)} for d, v in sorted(days.items())],
        "total_lists": len(rows),
        "total_items": total_items,
        "note": "按购物清单记录统计（item 数为清单条目），实际金额取决于采买渠道",
    }


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    from app.recipes import find_by_title
    recs = find_by_title("麻婆豆腐")[:1] + find_by_title("番茄")[:1]
    out = menu_cost(recs)
    print(json.dumps(out, ensure_ascii=False, indent=1)[:1200])
