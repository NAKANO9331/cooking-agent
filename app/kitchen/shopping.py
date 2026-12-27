"""购物清单引擎：多道菜缺失食材 → 智能合并去重 → 分类分组 → Markdown 导出

设计（对应需求）：
1. 智能聚合：同名同单位数量相加；不同单位经换算合并（用 nutrition.grams_of）
2. 分类分组：蔬菜豆制品 / 肉禽蛋水产 / 调料干货 / 主食杂粮 / 水果 / 其他
3. 导出：结构化 JSON + Markdown（带复选框，方便贴到 LINE/备忘录边买边勾）
"""
import re
from collections import defaultdict

from app.recommend.nutrition import grams_of

# ---------- 食材分类规则（关键词匹配，顺序优先） ----------
CATEGORY_KEYWORDS = [
    ("调料干货", ["鸡精", "鸡粉", "高汤", "清汤", "盐", "糖", "油", "酱油", "生抽", "老抽", "醋", "料酒", "蚝油", "酱", "淀粉",
                  "花椒", "辣椒", "八角", "桂皮", "香叶", "孜然", "芝麻", "蜂蜜", "豉油",
                  "可乐", "啤酒", "味精", "胡椒", "豆豉", "梅菜", "剁椒", "番茄酱", "咖喱", "蒸肉米粉"]),
    ("肉禽蛋水产", ["猪", "牛", "羊", "鸡", "鸭", "鹅", "肉", "骨", "腿", "翅", "蛋",
                    "鱼", "虾", "蟹", "贝", "鱿鱼", "蛤蜊", "花蛤", "海带"]),
    ("蔬菜豆制品", ["西红柿", "番茄", "菜", "豆腐", "腐竹", "豆", "瓜", "椒", "茄", "菇", "耳", "笋", "萝卜",
                    "葱", "蒜", "姜", "藕", "土豆", "红薯", "山药", "南瓜", "玉米",
                    "香菜", "韭菜", "芹菜", "菠菜", "西兰花", "花菜", "芦笋", "豆芽"]),
    ("主食杂粮", ["米", "面", "粉条", "粉丝", "挂面", "馒头", "饺子", "饼", "面粉", "面条"]),
    ("水果", ["苹果", "香蕉", "橙", "梨", "西瓜", "草莓", "葡萄", "桃", "猕猴桃", "芒果"]),
]

def classify(name: str) -> str:
    """按关键词规则给食材分类"""
    if name.endswith("菜") and not name.endswith(("梅干菜", "榨菜")):
        return "蔬菜豆制品"  # 先判，免得「油菜/油麦菜」被「油」归进调料
    for category, keywords in CATEGORY_KEYWORDS:
        if any(kw in name for kw in keywords):
            return category
    return "其他"


def _merge_items(items: list[dict]) -> list[dict]:
    """同名合并：同单位相加；不同单位换算后合并，用出现最多的单位"""
    # 按 name 分组
    by_name: dict[str, list[dict]] = defaultdict(list)
    for it in items:
        by_name[it["name"]].append(it)

    merged = []
    for name, group in by_name.items():
        if len(group) == 1:
            merged.append(dict(group[0]))
            continue
        # 多来源：尝试统一单位（用第一个非空单位，其余换算成克后累加）
        base_unit = next((g["unit"] for g in group if g.get("unit")), "g")
        total_g = 0.0
        has_amount = False
        for g in group:
            try:
                amount = float(g.get("amount", 0))
            except (TypeError, ValueError):
                continue
            has_amount = True
            total_g += grams_of(name, amount, g.get("unit", "g"))
        if has_amount:
            # 换算回基准单位（近似：基准单位每 1 对应的克数）
            per = grams_of(name, 1, base_unit)
            if per > 0:
                merged.append({"name": name, "amount": _fmt(total_g / per), "unit": base_unit})
            else:
                merged.append({"name": name, "amount": _fmt(total_g), "unit": "g"})
        else:
            merged.append({"name": name, "amount": "1", "unit": "份"})
    return merged


def _fmt(n: float) -> str:
    """数值格式化：整数不带小数点"""
    if abs(n - round(n)) < 0.05:
        return str(int(round(n)))
    return f"{n:.1f}"


def generate_shopping_list(recipes: list[dict]) -> dict:
    """生成购物清单。

    recipes: 选中的菜（推荐结果的 matched_recipes 完整对象，
             含 ingredients_used / seasonings，带 is_existing 标记）
    返回: {summary, categories: [{category, icon, items: [{name, amount, unit, optional?}]}],
           markdown, total_items, total_recipes}
    """
    missing_items: list[dict] = []
    for rec in recipes:
        # 主食材缺失项
        for ing in rec.get("ingredients_used", []):
            if not ing.get("is_existing"):
                missing_items.append({
                    "name": ing.get("name", ""), "amount": ing.get("amount", ""),
                    "unit": ing.get("unit", ""), "optional": False,
                })
        # 调料缺失项（可选调料标注）
        for s in rec.get("seasonings", []):
            if not s.get("is_existing"):
                missing_items.append({
                    "name": s.get("name", ""), "amount": s.get("amount", ""),
                    "unit": s.get("unit", ""), "optional": bool(s.get("optional")),
                })

    # 过滤空名，合并
    missing_items = [it for it in missing_items if it.get("name")]
    merged = _merge_items(missing_items)
    merged.sort(key=lambda x: x["name"])

    # 分类分组
    groups: dict[str, list[dict]] = defaultdict(list)
    for it in merged:
        groups[classify(it["name"])].append(it)

    # 分类顺序固定
    order = ["蔬菜豆制品", "肉禽蛋水产", "调料干货", "主食杂粮", "水果", "其他"]
    categories = []
    for cat in order:
        if groups[cat]:
            categories.append({
                "category": cat,
                "items": groups[cat],
            })

    # Markdown 生成
    md_lines = [f"# 购物清单（{len(recipes)} 道菜 · 需补充 {len(merged)} 种）", ""]
    for cat in categories:
        md_lines.append(f"## {cat['category']}")
        for it in cat["items"]:
            opt = "（可选）" if it.get("optional") else ""
            md_lines.append(f"- [ ] {it['name']} {it['amount']}{it['unit']}{opt}")
        md_lines.append("")

    return {
        "summary": f"已选 {len(recipes)} 道菜，共需补充 {len(merged)} 种食材",
        "categories": categories,
        "markdown": "\n".join(md_lines).strip(),
        "total_items": len(merged),
        "total_recipes": len(recipes),
    }


def save_history(user_id: int, recipes: list[dict], result: dict) -> None:
    """购物清单存历史（shopping_lists 表，周开支统计用）"""
    import json
    import time

    from app.core.auth import _connect, _lock
    with _lock, _connect() as conn:
        conn.execute(
            "INSERT INTO shopping_lists (user_id, recipe_ids_json, merged_items_json, summary, created_at) "
            "VALUES (?,?,?,?,?)",
            (user_id,
             json.dumps([r.get("id", r.get("title", "")) for r in recipes], ensure_ascii=False),
             json.dumps(result.get("categories", []), ensure_ascii=False),
             result.get("summary", ""), time.time()),
        )
