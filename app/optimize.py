"""优化 1.0 新增引擎：保鲜权重 / 调料缩放 / 膳食平衡分 / 翻车救场 / 季节平替 / 成就战报
"""
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# ---------- ① 保鲜衰减权重 ----------

def freshness_weight(item: dict) -> float:
    """食材新鲜度权重：临期越近权重越高（推荐置顶消耗）
    返回 0-3 权重：>3天=0.5, 3天内=1.5, 1天内=3.0, 过期=0(不应出现在冰箱)
    """
    expire = item.get("expire_at") or 0
    if not expire:
        return 0.5
    remain_days = (expire - time.time()) / 86400
    if remain_days <= 0:
        return 0.0
    if remain_days <= 1:
        return 3.0
    if remain_days <= 3:
        return 1.5
    return 0.5


def urgent_fridge_items(items: list[dict]) -> list[dict]:
    """临期食材（≤3天）置顶列表"""
    urgent = [it for it in items if 0 < freshness_weight(it) >= 1.5]
    urgent.sort(key=lambda it: it.get("expire_at", 0))
    return urgent


# ---------- ② 非线性调料缩放（1/2/4人份盐/辣对数递减） ----------

def scale_seasonings(recipe: dict, target_servings: int) -> dict:
    """调料按人数非线性缩放：基准 2 人份，人数越多每份调料增长越缓（对数）
    盐/糖/酱等咸甜调料：scale = ln(n)/ln(2) 的 0.7 次方（大锅不翻车）
    干辣椒等辣味：按份数线性略减（避免过量）
    """
    base = max(recipe.get("servings", 2), 1)
    if target_servings <= base:
        return recipe
    ratio = target_servings / base
    # 对数缩放：人数翻倍时调料只加 ~70%
    scale = (ratio ** 0.7) if ratio > 1 else 1.0
    spicy = ("辣椒", "花椒", "藤椒", "胡椒", "芥末", "辣")
    out = []
    for s in recipe.get("seasonings", []):
        amt = s.get("amount", "")
        try:
            v = float(amt)
        except (TypeError, ValueError):
            out.append(s)
            continue
        factor = 0.6 if any(k in s.get("name", "") for k in spicy) else scale
        s = dict(s)
        s["amount"] = str(round(v * factor, 1))
        out.append(s)
    return {**recipe, "seasonings": out}


# ---------- ③ 膳食平衡分（1-100） ----------

def diet_score(recipe: dict) -> dict:
    """宏量营养膳食评分：蛋白/脂肪/碳水比例 vs 理想餐盘（蛋白25-35% 脂肪20-30% 碳水40-55%）
    返回 {score, level, breakdown}
    """
    nh = recipe.get("nutrition_highlights", {}) or {}
    p, f, c = nh.get("protein_g", 0), nh.get("fat_g", 0), nh.get("carbs_g", 0)
    total = p * 4 + f * 9 + c * 4
    if total <= 0:
        return {"score": 50, "level": "数据不足", "breakdown": {}}
    p_r, f_r, c_r = (p * 4) / total, (f * 9) / total, (c * 4) / total
    # 理想区间：蛋白 0.25-0.35，脂肪 0.20-0.30，碳水 0.40-0.55
    def _prox(r, lo, hi):
        return 1.0 if lo <= r <= hi else max(0.0, 1 - abs(r - (lo + hi) / 2) * 3)
    s = round(100 * (0.4 * _prox(p_r, 0.25, 0.35) + 0.3 * _prox(f_r, 0.20, 0.30) + 0.3 * _prox(c_r, 0.40, 0.55)))
    level = "优秀" if s >= 80 else "良好" if s >= 60 else "一般" if s >= 40 else "需调整"
    return {"score": s, "level": level,
            "breakdown": {"protein_ratio": round(p_r, 2), "fat_ratio": round(f_r, 2), "carbs_ratio": round(c_r, 2)}}


# ---------- ④ 翻车救场公式 ----------

RESCUE_RULES = [
    ("咸了", ["加土豆块/豆腐吸盐", "加少量糖中和", "加水或高汤稀释", "多配白米饭"]),
    ("太咸", ["加土豆块/豆腐吸盐", "加少量糖中和", "加水或高汤稀释"]),
    ("酸了", ["加小苏打(少量,1-2g)", "加糖中和", "加少量牛奶"]),
    ("太辣", ["加糖或蜂蜜", "加奶/椰浆/酸奶", "加土豆/山药吸辣", "多配主食"]),
    ("苦了", ["加糖", "加少量蜂蜜", "加柠檬汁(限某些菜)"]),
    ("甜了", ["加盐(少量)提味", "加醋中和", "加清水稀释"]),
    ("油太多", ["加蔬菜吸油", "撇去表面浮油", "加柠檬汁解腻"]),
    ("粘锅了", ["加少量热水(不要冷水)", "小火收汁", "加料酒/水化开锅底焦层"]),
    ("没熟", ["回锅小火焖2-3分钟", "微波炉中火1分钟", "加少量水盖盖焖"]),
    ("糊了", ["去掉糊的部分", "换锅,别用铲子翻底", "加新料掩盖糊味"]),
    ("太淡", ["加盐(分次少量)", "加生抽/蚝油提鲜", "加鸡精/味精"]),
    ("肉太老", ["加小苏打水(1g/500g肉)腌10分钟", "改小火,缩短烹饪时间", "加淀粉上浆"]),
    ("汤太稀", ["加水淀粉勾芡", "加土豆泥/藕粉", "大火收汁"]),
    ("汤太稠", ["加开水/高汤", "加少量白醋"]),
    ("蛋腥味", ["加料酒/白醋", "加姜汁", "打蛋时加几滴柠檬汁"]),
    ("鱼腥味", ["加姜片/料酒", "加醋", "加花椒水"]),
    ("米饭夹生", ["加少量热水盖盖再焖10分钟", "微波炉加湿再热"]),
    ("面条坨了", ["过凉水", "加少量油拌开", "加汤重新煮开"]),
    ("炸物不脆", ["复炸30秒(高油温)", "裹粉再炸", "出锅后立即沥油"]),
    ("面包太硬", ["微波炉湿布包30秒", "烤箱150度复烤3分钟"]),
]
KEYWORDS = {"咸": "咸了", "酸": "酸了", "辣": "太辣", "苦": "苦了", "甜": "甜了",
            "油": "油太多", "糊": "糊了", "生": "没熟", "老": "肉太老", "稀": "汤太稀",
            "稠": "汤太稠", "腥": "蛋腥味", "夹生": "米饭夹生", "坨": "面条坨了",
            "不脆": "炸物不脆", "硬": "面包太硬"}


def rescue_suggestion(problem: str) -> list[dict]:
    """翻车救场：输入问题描述 → 匹配救场公式"""
    prob = (problem or "").strip()
    for key, rule in RESCUE_RULES:
        if key in prob:
            return [{"problem": rule[0], "fixes": rule[1]}]
    # 关键词映射
    for kw, rule_name in KEYWORDS.items():
        if kw in prob:
            rule = next((r for r in RESCUE_RULES if r[0] == rule_name), None)
            if rule:
                return [{"problem": rule[0], "fixes": rule[1]}]
    return [{"problem": "其他情况", "fixes": ["先尝尝，判断缺什么", "小火调整，别急", "上网搜「菜名+补救」"]}]


# ---------- ⑤ 口感平衡矩阵（有干有湿有汤有菜） ----------

def texture_balance(recipes: list[dict]) -> dict:
    """菜单口感平衡检查：避免连续勾芡/全干/全汤"""
    def _texture(r: dict) -> str:
        title = r.get("title", "")
        steps = "".join(s.get("instruction", "") for s in r.get("steps", []))
        if any(k in title or k in steps for k in ("汤", "羹", "粥", "炖", "煮", "涮")):
            return "湿(带汤)"
        if any(k in steps for k in ("勾芡", "挂汁", "烧汁", "浇汁")):
            return "湿(勾芡)"
        return "干(炒/炸/烤)"
    ts = [_texture(r) for r in recipes]
    wet = sum(1 for t in ts if t.startswith("湿"))
    dry = sum(1 for t in ts if t == "干(炒/炸/烤)")
    n = len(recipes)
    if n < 2:
        return {"ok": True, "note": "菜太少，不用平衡", "textures": ts}
    ok = wet >= 1 and dry >= 1
    note = "✅ 干湿搭配合理" if ok else ("⚠️ 全是干菜，建议加一道汤/炖菜" if dry == n else "⚠️ 全是汤菜，建议加一道炒/炸菜")
    return {"ok": ok, "note": note, "textures": ts}


# ---------- ⑥ 季节价格平替 ----------

SEASONAL = {
    "西红柿": {"seasons": [6, 7, 8, 9], "alt": ["番茄罐头", "圣女果"]},
    "黄瓜": {"seasons": [5, 6, 7, 8], "alt": ["西葫芦", "冬瓜"]},
    "茄子": {"seasons": [6, 7, 8], "alt": ["西葫芦", "南瓜"]},
    "丝瓜": {"seasons": [6, 7, 8, 9], "alt": ["西葫芦", "黄瓜"]},
    "冬瓜": {"seasons": [6, 7, 8, 9], "alt": ["南瓜", "白萝卜"]},
    "西瓜": {"seasons": [6, 7, 8], "alt": ["甜瓜", "梨"]},
    "白萝卜": {"seasons": [10, 11, 12, 1, 2], "alt": ["胡萝卜", "山药"]},
    "白菜": {"seasons": [10, 11, 12, 1, 2], "alt": ["娃娃菜", "包菜"]},
    "菠菜": {"seasons": [10, 11, 12, 1, 2, 3], "alt": ["小油菜", "生菜"]},
    "冬笋": {"seasons": [11, 12, 1, 2], "alt": ["竹笋干", "莴笋"]},
    "草莓": {"seasons": [2, 3, 4, 5], "alt": ["蓝莓", "樱桃"]},
}


def seasonal_suggestion(ingredients: list[dict], month: int | None = None) -> list[dict]:
    """季节平替建议：非时令且价格高的食材 → 平替"""
    from app.cost import get_price
    month = month or time.localtime().tm_mon
    out = []
    for ing in ingredients:
        name = ing.get("name", "")
        info = SEASONAL.get(name)
        if info and month not in info["seasons"]:
            price = get_price(name) or 0
            out.append({
                "ingredient": name, "month": month, "price_per_jin": price,
                "not_in_season": True, "alternatives": info["alt"],
                "hint": f"{name}现在不是时令，价格偏高，可用{'/'.join(info['alt'])}平替"},
            )
    return out


# ---------- ⑨ 成就战报 ----------

def cook_report(recipe: dict, consumed: list, removed: list) -> dict:
    """烹饪成就战报：消耗食材 / 省时 / 对比外卖省钱精算"""
    from app.cost import recipe_cost
    cost = recipe_cost(recipe)
    servings = max(recipe.get("servings", 2), 1)
    home_cost = cost["total_cost"]
    # 外卖均价估算：家常菜 25-35 元/份（城市参考）
    takeout_per = 30
    takeout_total = takeout_per * servings
    saved = max(0, round(takeout_total - home_cost, 1))
    cook_min = recipe.get("prep_time_minutes", 5) + recipe.get("cook_time_minutes", 10)
    return {
        "title": recipe.get("title", ""),
        "home_cost": home_cost,
        "takeout_estimate": takeout_total,
        "saved_yuan": saved,
        "cook_minutes": cook_min,
        "takeout_time_estimate": 40,
        "saved_minutes": max(0, 40 - cook_min),
        "ingredients_used": len(consumed) + len(removed),
        "cheer": f"👍 这一餐自己做省了 {saved} 元，比点外卖快 {max(0, 40 - cook_min)} 分钟！",
    }
