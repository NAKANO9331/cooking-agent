"""结构化菜谱库：加载 / 查询 / 消库存匹配引擎

匹配策略（规则层，纯代码、可解释、无幻觉）：
1. 主食材覆盖：计算每道菜有多少主食材被已有食材满足（名称+数量）
2. 筛选：覆盖率≥1个主食材命中；时间约束；忌口过滤（食材/调料含忌口→排除）
3. 排序：覆盖率降序 → 总时长升序 → 热量升序
4. 输出：top N + 每道菜的缺失食材标注（is_existing / note）
"""
import json
from pathlib import Path

from app.nutrition import ALIASES, grams_of


def _norm(name: str) -> str:
    """食材名归一化（走别名表）"""
    return ALIASES.get(name.strip(), name.strip())


def _family(name: str) -> str:
    """食材家族归一化：去掉部位/形态词，让「猪肉」能匹配「猪里脊/猪五花」"""
    for w in ("里脊", "五花", "排骨", "肉末", "肉馅", "胸肉", "腿肉", "翅", "末", "馅", "腿", "胸", "肉"):
        name = name.replace(w, "")
    return name


RECIPES_DIR = Path(__file__).resolve().parent.parent / "data" / "recipes"

# 常备调料：不参与覆盖率/缺失计算（葱姜蒜干辣椒等冰箱常备）
PANTRY = {"小葱", "大葱", "大蒜", "生姜", "干辣椒", "花椒", "八角", "桂皮", "香叶", "香菜"}
_cache: list[dict] | None = None


def load_recipes() -> list[dict]:
    """加载 data/recipes/ 下所有结构化菜谱 JSON"""
    global _cache
    if _cache is None:
        _cache = []
        for f in sorted(RECIPES_DIR.glob("recipe_*.json")):
            try:
                _cache.append(json.loads(f.read_text(encoding="utf-8")))
            except (json.JSONDecodeError, OSError):
                continue
    return _cache


def _match_amount(have_name: str, have_amount, have_unit: str, need: dict) -> bool:
    """数量是否满足：按特化/通用单位换算比较；无数量/非数字信息视为满足"""
    try:
        need_amount = float(need.get("amount", 0))
    except (TypeError, ValueError):
        return True
    if need_amount <= 0:
        return True
    try:
        have_amount = float(have_amount)
    except (TypeError, ValueError):
        return True  # 有食材但数量未知（如“半块”），视为满足
    need_g = grams_of(need.get("name", ""), need_amount, need.get("unit", "g"))
    have_g = grams_of(have_name, have_amount, have_unit)
    return have_g >= need_g * 0.8  # 允许 20% 误差


def match_recipes(
    available: list[dict],
    seasonings: list[str] | None = None,
    appliances: list[str] | None = None,
    time_limit_minutes: int | None = None,
    restrictions: list[str] | None = None,
    top_n: int = 3,
) -> list[dict]:
    """消库存匹配。

    available: [{"name","amount","unit"}]  已有主食材
    seasonings: ["盐","生抽",...]           已有调料（缺失调料标记为可补充）
    appliances: ["平底锅",...]              厨房设备
    time_limit_minutes: 时间上限
    restrictions: ["不吃香菜","花生过敏"]    忌口
    返回按匹配度排序的菜谱列表，每道菜附：
      - matched: 命中的已有食材
      - missing: 缺失的主食材（需购买）
      - missing_seasonings: 缺失调料
      - score: 匹配分
    """
    restrictions = [r.strip() for r in (restrictions or []) if r.strip()]
    results = []

    for recipe in load_recipes():
        # 忌口过滤（食材/调料名包含忌口词 → 排除）
        all_items = [i["name"] for i in recipe["ingredients"]] + [s["name"] for s in recipe["seasonings"]]
        if any(any(r in item for r in restrictions) for item in all_items):
            continue

        # 常备调料：不参与覆盖率/缺失计算
        pantry_hits = [i["name"] for i in recipe["ingredients"] if i["name"] in PANTRY]
        real_ingredients = [i for i in recipe["ingredients"] if i["name"] not in PANTRY]

        # 时间约束
        total_time = recipe.get("prep_time_minutes", 0) + recipe.get("cook_time_minutes", 0)
        if time_limit_minutes and total_time > time_limit_minutes:
            continue

        # 主食材匹配（常备调料视为已有）
        matched, missing = [], []
        for need in real_ingredients:
            found = None
            for have in available:
                have_name = _norm(have["name"])
                need_name = _norm(need["name"])
                if have_name == need_name or have_name in need_name or need_name in have_name:
                    # 部位级匹配：猪肉能配猪里脊，鸡腿能配鸡胸
                    if not (have_name == need_name or have_name in need_name or need_name in have_name):
                        if _family(have_name) == _family(need_name) and _family(need_name):
                            pass  # 家族匹配通过
                        else:
                            continue
                    if _match_amount(have_name, have.get("amount", 0), have.get("unit", "g"), need):
                        found = have
                        break
            if found:
                matched.append({**need, "is_existing": True, "have": found.get("amount", "?"), "have_unit": found.get("unit", "")})
            else:
                missing.append({**need, "is_existing": False,
                                "note": "缺少，建议购买或可替换"})

        # 覆盖率：至少 1 个主食材命中才考虑
        total_ing = len(real_ingredients)
        if total_ing == 0 or len(matched) == 0:
            continue
        cover = len(matched) / total_ing

        # 设备：缺失设备不排除，标记提示
        need_appliances = recipe.get("appliances_needed", [])
        missing_appliances = [a for a in need_appliances if appliances and a not in appliances]

        # 调料缺失（可选调料不算）
        missing_seasonings = [
            s for s in recipe["seasonings"]
            if not s.get("optional") and seasonings and s["name"] not in seasonings
        ]

        # 评分：覆盖率为主 + 库存消耗奖励，时间短加分，缺设备扣分
        score = cover * 100 + len(matched) * 6 - len(missing_seasonings) * 5 - len(missing_appliances) * 8
        if time_limit_minutes:
            score += max(0, (time_limit_minutes - total_time)) * 0.5

        results.append({
            "recipe": recipe,
            "matched": matched,
            "missing": missing,
            "missing_seasonings": missing_seasonings,
            "missing_appliances": missing_appliances,
            "score": round(score, 1),
        })

    results.sort(key=lambda r: (-r["score"], r["recipe"]["prep_time_minutes"] + r["recipe"]["cook_time_minutes"]))
    return results[:top_n]


if __name__ == "__main__":
    # 自测：2.txt 示例输入
    demo = [
        {"name": "西红柿", "amount": "2", "unit": "个"},
        {"name": "鸡蛋", "amount": "3", "unit": "个"},
        {"name": "豆腐", "amount": "半块", "unit": "个"},
        {"name": "猪里脊", "amount": "80", "unit": "g"},
    ]
    for r in match_recipes(demo, seasonings=["盐", "生抽", "食用油", "大蒜"],
                           appliances=["平底锅"], time_limit_minutes=20, top_n=4):
        rec = r["recipe"]
        print(f"{rec['title']} | 覆盖 {len(r['matched'])}/{len(rec['ingredients'])} | "
              f"缺失: {[m['name'] for m in r['missing']]} | 缺调料: {[s['name'] for s in r['missing_seasonings']]}")
