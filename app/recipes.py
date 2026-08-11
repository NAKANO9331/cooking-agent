"""结构化菜谱库：DB（recipes 表）优先，JSON 文件兜底自动入库

对应后端方案：菜谱以关系表存储（食材/调料/步骤 JSON 字段），
既保留关系型查询能力，又保留嵌套数据的灵活性。
JSON 文件仍是数据源（build_recipes.py 生成），首次读取自动迁移入库。
"""
import json
from pathlib import Path

from app.auth import _connect, _lock

RECIPES_DIR = Path(__file__).resolve().parent.parent / "data" / "recipes"
_cache: list[dict] | None = None
_migrated = False


def _load_from_files() -> list[dict]:
    """从 JSON 文件加载（数据源）"""
    recipes = []
    for f in sorted(RECIPES_DIR.glob("recipe_*.json")):
        try:
            recipes.append(json.loads(f.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError):
            continue
    return recipes


def _migrate_to_db() -> None:
    """把 JSON 文件菜谱增量灌入 recipes 表（幂等：已存在跳过）"""
    recipes = _load_from_files()
    if not recipes:
        return
    with _lock, _connect() as conn:
        existing = {r[0] for r in conn.execute("SELECT id FROM recipes").fetchall()}
        added = 0
        for r in recipes:
            if r["id"] in existing:
                continue
            n = r.get("nutrition_highlights", {})
            conn.execute(
                """INSERT INTO recipes (id, title, description, cuisine,
                   prep_time_minutes, cook_time_minutes, servings, difficulty,
                   calories_kcal, protein_g, fat_g, carbs_g, appliances_json,
                   ingredients_json, seasonings_json, steps_json,
                   substitutions_json, tags_json, source, verified)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (r["id"], r["title"], r.get("description", ""), r.get("cuisine", ""),
                 r["prep_time_minutes"], r["cook_time_minutes"], r.get("servings", 2),
                 r.get("difficulty", "简单"), r.get("calories_kcal", 0),
                 n.get("protein_g", 0), n.get("fat_g", 0), n.get("carbs_g", 0),
                 json.dumps(r.get("appliances_needed", []), ensure_ascii=False),
                 json.dumps(r.get("ingredients", []), ensure_ascii=False),
                 json.dumps(r.get("seasonings", []), ensure_ascii=False),
                 json.dumps(r.get("steps", []), ensure_ascii=False),
                 json.dumps(r.get("substitutions", []), ensure_ascii=False),
                 json.dumps(r.get("tags", []), ensure_ascii=False),
                 r.get("source", ""), 1 if r.get("verified") else 0),
            )


def _row_to_recipe(row) -> dict:
    """DB 行 → 菜谱 dict（与 JSON 结构一致）"""
    return {
        "id": row[0], "title": row[1], "description": row[2] or "",
        "cuisine": row[3] or "", "prep_time_minutes": row[4] or 0,
        "cook_time_minutes": row[5] or 0, "servings": row[6] or 2,
        "difficulty": row[7] or "简单", "calories_kcal": row[8] or 0,
        "nutrition_highlights": {"protein_g": row[9] or 0, "fat_g": row[10] or 0, "carbs_g": row[11] or 0},
        "appliances_needed": json.loads(row[12] or "[]"),
        "ingredients": json.loads(row[13] or "[]"),
        "seasonings": json.loads(row[14] or "[]"),
        "steps": json.loads(row[15] or "[]"),
        "substitutions": json.loads(row[16] or "[]"),
        "tags": json.loads(row[17] or "[]"),
        "source": row[18] or "", "verified": bool(row[19]),
    }


def load_recipes() -> list[dict]:
    """加载全部菜谱（DB 优先；JSON 有新增时自动增量入库）"""
    global _cache
    if _cache is not None:
        return _cache
    with _lock, _connect() as conn:
        rows = conn.execute(
            "SELECT id,title,description,cuisine,prep_time_minutes,cook_time_minutes,servings,"
            "difficulty,calories_kcal,protein_g,fat_g,carbs_g,appliances_json,ingredients_json,"
            "seasonings_json,steps_json,substitutions_json,tags_json,source,verified FROM recipes"
        ).fetchall()
    if len(rows) < len(_load_from_files()):
        # 增量迁移：JSON 有新增文件（如 3688 解析产物）
        _migrate_to_db()
        with _lock, _connect() as conn:
            rows = conn.execute(
                "SELECT id,title,description,cuisine,prep_time_minutes,cook_time_minutes,servings,"
                "difficulty,calories_kcal,protein_g,fat_g,carbs_g,appliances_json,ingredients_json,"
                "seasonings_json,steps_json,substitutions_json,tags_json,source,verified FROM recipes"
            ).fetchall()
    _cache = [_row_to_recipe(r) for r in rows]
    return _cache


def get_recipe(recipe_id: str) -> dict | None:
    """按 ID 查菜谱（consume 扣减用）"""
    return next((r for r in load_recipes() if r["id"] == recipe_id), None)


def refresh_cache() -> None:
    """build 后调用：清缓存强制重读"""
    global _cache
    _cache = None


def find_by_title(query: str, limit: int = 5) -> list[dict]:
    """指定点菜：按菜名模糊匹配（包含关系），返回候选菜谱

    匹配优先级：完整包含 > 关键词包含；按菜名长度排序（越短越精确）
    """
    q = (query or "").strip()
    if not q:
        return []
    recipes = load_recipes()
    exact, partial = [], []
    for rec in recipes:
        title = rec.get("title", "")
        if q == title:
            exact.append(rec)
        elif q in title or title in q:
            partial.append(rec)
    exact.sort(key=lambda r: len(r.get("title", "")))
    partial.sort(key=lambda r: len(r.get("title", "")))
    return (exact + partial)[:limit]


# 常备调料：不参与覆盖率/缺失计算（葱姜蒜干辣椒等冰箱常备）
PANTRY = {"小葱", "大葱", "大蒜", "生姜", "干辣椒", "花椒", "八角", "桂皮", "香叶", "香菜"}


# ---------- 消库存匹配引擎（规则驱动） ----------
from app.nutrition import ALIASES, grams_of


def _norm(name: str) -> str:
    """食材名归一化（走别名表）"""
    return ALIASES.get(name.strip(), name.strip())


def _family(name: str) -> str:
    """食材家族归一化：去掉部位/形态词，让「猪肉」能匹配「猪里脊/猪五花」"""
    for w in ("里脊", "五花", "排骨", "肉末", "肉馅", "胸肉", "腿肉", "翅", "末", "馅", "腿", "胸", "肉"):
        name = name.replace(w, "")
    # 椒类互通：红尖椒/红椒/青椒/彩椒/辣椒 可互相替代（配菜级）
    if "椒" in name and len(name) <= 4:
        return "椒"
    return name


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
    seasonings: ["盐","生抽",...]           已有调料
    appliances: ["平底锅",...]              厨房设备
    time_limit_minutes: 时间上限
    restrictions: ["不吃香菜","花生过敏"]    忌口
    返回按匹配度排序的菜谱列表（含 matched/missing/missing_seasonings/score）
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
                # 直接匹配：同名/包含
                if have_name == need_name or have_name in need_name or need_name in have_name:
                    if _match_amount(have_name, have.get("amount", 0), have.get("unit", "g"), need):
                        found = have
                        break
                # 家族匹配：猪肉→猪里脊、鸡腿→鸡胸、红尖椒→青椒
                elif _family(have_name) == _family(need_name) and _family(need_name):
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

        # 评分：覆盖率为主 + 库存消耗奖励，缺失主食材重罚（零缺失优先），时间短加分，缺设备扣分
        score = cover * 100 + len(matched) * 6 - len(missing) * 30 - len(missing_seasonings) * 5 - len(missing_appliances) * 8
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
