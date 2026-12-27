"""结构化菜谱库：DB（recipes 表）优先，JSON 文件兜底自动入库

对应后端方案：菜谱以关系表存储（食材/调料/步骤 JSON 字段），
既保留关系型查询能力，又保留嵌套数据的灵活性。
JSON 文件仍是数据源（build_recipes.py 生成），首次读取自动迁移入库。
"""
import json
import re
from functools import lru_cache
from pathlib import Path

from app.core.auth import _connect, _lock, init_db

RECIPES_DIR = Path(__file__).resolve().parents[2] / "data" / "recipes"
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
    """同步 JSON 菜谱资料到 recipes 表，更新已存在的菜谱。"""
    recipes = _load_from_files()
    if not recipes:
        return
    with _lock, _connect() as conn:
        for r in recipes:
            n = r.get("nutrition_highlights", {})
            conn.execute(
                """INSERT INTO recipes (id, title, description, cuisine,
                   prep_time_minutes, cook_time_minutes, servings, difficulty,
                   calories_kcal, protein_g, fat_g, carbs_g, appliances_json,
                   ingredients_json, seasonings_json, steps_json,
                   substitutions_json, tags_json, source, verified)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET
                   title=excluded.title, description=excluded.description, cuisine=excluded.cuisine,
                   prep_time_minutes=excluded.prep_time_minutes, cook_time_minutes=excluded.cook_time_minutes,
                   servings=excluded.servings, difficulty=excluded.difficulty,
                   calories_kcal=excluded.calories_kcal, protein_g=excluded.protein_g, fat_g=excluded.fat_g,
                   carbs_g=excluded.carbs_g, appliances_json=excluded.appliances_json,
                   ingredients_json=excluded.ingredients_json, seasonings_json=excluded.seasonings_json,
                   steps_json=excluded.steps_json, substitutions_json=excluded.substitutions_json,
                   tags_json=excluded.tags_json, source=excluded.source, verified=excluded.verified""",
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
                 r.get("source", ""), bool(r.get("verified"))),
            )


def _clean_amount(v):
    """「300.0」→「300」、「1.50」→「1.5」（资料里数量是字符串，显示与 LLM 看到的都更自然）"""
    if isinstance(v, str) and re.fullmatch(r"\d+\.\d+", v.strip()):
        return f"{float(v):g}"
    return v


def _clean_items(items: list) -> list:
    return [{**i, "amount": _clean_amount(i.get("amount", ""))} for i in items]


def _row_to_recipe(row) -> dict:
    """DB 行 → 菜谱 dict（与 JSON 结构一致）"""
    return {
        "id": row[0], "title": row[1], "description": row[2] or "",
        "cuisine": row[3] or "", "prep_time_minutes": row[4] or 0,
        "cook_time_minutes": row[5] or 0, "servings": row[6] or 2,
        "difficulty": row[7] or "简单", "calories_kcal": row[8] or 0,
        "nutrition_highlights": {"protein_g": row[9] or 0, "fat_g": row[10] or 0, "carbs_g": row[11] or 0},
        "appliances_needed": json.loads(row[12] or "[]"),
        "ingredients": _clean_items(json.loads(row[13] or "[]")),
        "seasonings": _clean_items(json.loads(row[14] or "[]")),
        "steps": json.loads(row[15] or "[]"),
        "substitutions": json.loads(row[16] or "[]"),
        "tags": json.loads(row[17] or "[]"),
        "source": row[18] or "", "verified": bool(row[19]),
    }


def load_recipes() -> list[dict]:
    """加载全部菜谱（DB 优先；启动时同步 JSON 来源资料）。"""
    global _cache
    if _cache is not None:
        return _cache
    init_db()  # 幂等建表：脚本/测试直接 import 时也能用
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
    from app.core.locale_tw import to_display
    recipes = load_recipes()
    # 同时比对内部名与台湾显示名：「番茄炒蛋」能找到「西红柿炒蛋」，反之亦然
    q_disp = to_display(q)
    exact, partial = [], []
    for rec in recipes:
        title = rec.get("title", "")
        t_disp = to_display(title)
        if q in (title,) or q_disp == t_disp:
            exact.append(rec)
        elif q in title or title in q or q_disp in t_disp or t_disp in q_disp:
            partial.append(rec)
    exact.sort(key=lambda r: len(r.get("title", "")))
    partial.sort(key=lambda r: len(r.get("title", "")))
    return (exact + partial)[:limit]


# 常备调料：不参与覆盖率/缺失计算（葱姜蒜干辣椒等冰箱常备）
PANTRY = {"小葱", "大葱", "大蒜", "生姜", "干辣椒", "花椒", "八角", "桂皮", "香叶", "香菜"}

# 家里一定有的基本调味料（不列入缺料/购物清单）：油盐糖酱醋酒、胡椒、鸡粉、淀粉、水
STAPLE_SEASONINGS = {
    "盐", "食盐", "精盐", "糖", "白糖", "白砂糖", "砂糖", "细砂糖", "绵白糖",
    "油", "食用油", "色拉油", "植物油", "花生油", "菜籽油", "大豆油", "调和油", "香油", "芝麻油", "麻油",
    "酱油", "生抽", "老抽", "醋", "白醋", "米醋", "香醋", "陈醋", "料酒", "米酒", "黄酒", "绍酒",
    "胡椒粉", "白胡椒粉", "黑胡椒粉", "鸡精", "鸡粉", "味精",
    "水", "清水", "开水", "温水", "热水", "冷水", "淀粉", "水淀粉", "湿淀粉", "生粉", "玉米淀粉",
}
_AROMATIC_RE = re.compile(r"^(?:(?:香|小|大)?葱(?:花|段|末|丝|白|碎|结)?|(?:生|老)?姜(?:片|丝|末|块|米|汁|蓉)?"
                          r"|大?蒜(?:末|片|泥|瓣|蓉|米|子|头|粒)?|葱姜(?:蒜)?(?:末|片|丝|水)?)$")


def is_pantry(name: str) -> bool:
    """常备品：葱姜蒜等辛香料 + 基本调味料，视为家里已有"""
    name = (name or "").strip()
    return name in PANTRY or name in STAPLE_SEASONINGS or bool(_AROMATIC_RE.match(name))


# ---------- 消库存匹配引擎（规则驱动） ----------
from app.recommend.nutrition import ALIASES, grams_of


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


_FORM_SUFFIXES = ("片", "丝", "丁", "块", "末", "段", "条", "粒", "碎", "泥", "液", "清", "黄", "仁", "瓣")


def _name_match(have: str, need: str) -> bool:
    """食材名匹配：同名，或只差形态词（鸡蛋↔鸡蛋液、牛肉↔牛肉片）。
    不做任意子串：否则「鸡」会误配「鸡蛋」、「豆腐」误配「豆腐皮」、「番茄」误配「番茄酱」"""
    if have == need:
        return True
    short, long_ = (have, need) if len(have) < len(need) else (need, have)
    return long_.startswith(short) and long_[len(short):] in _FORM_SUFFIXES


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


# 「我喜欢吃 / 不喜欢吃」里的类别词 → 食材关键词（菜名只比对原词：「鱼香肉丝」没有鱼）
TASTE_GROUPS = {
    "鸡肉": ["鸡胸", "鸡腿", "鸡翅", "鸡肉", "鸡块", "鸡丁", "鸡爪", "土鸡", "乌鸡", "三黄鸡", "童子鸡", "整鸡"],
    "猪肉": ["猪", "五花", "里脊", "排骨", "肉末", "肉馅", "腊肉", "培根", "火腿", "香肠"],
    "牛肉": ["牛肉", "牛腩", "牛里脊", "肥牛", "牛腱", "牛排", "牛尾", "牛肚", "牛百叶"],
    "羊肉": ["羊"],
    "海鲜": ["虾", "蟹", "鱼", "鱿", "墨鱼", "章鱼", "贝", "蛤", "蚝", "蛏", "螺", "海参", "鲍鱼"],
    "内脏": ["肝", "猪肚", "牛肚", "肥肠", "大肠", "腰花", "猪腰", "鸡胗", "鸭胗", "百叶", "鸭血", "猪血", "鸡杂", "鸡心"],
    "菇类": ["菇", "蘑", "菌", "木耳"],
}
# 名字里有类别关键词、其实不属于该类的（蒸鱼豉油是酱油、海鲜酱是甜面酱类，都不含海鲜）
TASTE_GROUP_EXCEPT = {"海鲜": ["蒸鱼豉油", "海鲜酱"]}
TASTE_LIKE_TITLE, TASTE_LIKE_ITEM, TASTE_LIKE_CAP = 20, 10, 30
TASTE_DISLIKE_MINOR = 15   # 不喜欢的只出现在调料/葱姜蒜这类配角：扣分（可以不放），不整道排除


# 同义词组里要额外串起来的（台湾⇄内部对照表以外的）
EXTRA_SYNONYMS = [("番茄", "圣女果")]


@lru_cache(maxsize=1)
def _synonym_groups() -> dict[str, frozenset[str]]:
    """食材同义词组（内部简体）：台湾⇄内部用语对照（番茄＝西红柿、马铃薯＝土豆…）+ EXTRA_SYNONYMS
    不用营养别名表展开：它为了查营养会把相近食材归一类（辣椒→青椒、豆瓣→蚕豆），拿来做忌口会误伤"""
    from app.core.locale_tw import FOOD_PAIRS, TW_INPUT_ALIASES, _tw2s
    pairs = [(_tw2s.convert(a), _tw2s.convert(b)) for a, b in FOOD_PAIRS] + list(TW_INPUT_ALIASES.items())
    pairs += [(a, n) for a, n in EXTRA_SYNONYMS]
    groups: dict[str, set[str]] = {}
    for a, b in pairs:
        if a == b:
            continue
        g = groups.get(a, {a}) | groups.get(b, {b})
        for w in g:
            groups[w] = g
    return {w: frozenset(g) for w, g in groups.items()}


def food_keys(term: str) -> tuple[set[str], set[str]]:
    """一个忌口／喜好词 → (比对菜名用的词, 比对食材名用的词)
    菜名只比同义词（「鱼香肉丝」没有鱼）；食材名再加上类别展开（海鲜 → 虾、蟹、鱼…）"""
    names = set(_synonym_groups().get(term, ())) | {term}
    return names, names | set(TASTE_GROUPS.get(term, ()))


_RESTRICTION_AFFIX = re.compile(r"^(?:不吃|不要|不能吃|忌口?|戒)|(?:过敏|不吃)$")


def clean_restriction(r: str) -> str:
    """「不吃香菜」「花生过敏」→「香菜」「花生」（解析或使用者有时会把整句当忌口）"""
    return _RESTRICTION_AFFIX.sub("", (r or "").strip()).strip()


def _taste_hit(term: str, title: str, items: list[str]) -> list[str]:
    """喜好词命中在哪：返回 ["title"] / 命中的食材名；没命中返回 []"""
    title_keys, item_keys = food_keys(term)
    if any(k in title for k in title_keys):
        return ["title"]
    skip = TASTE_GROUP_EXCEPT.get(term, ())
    return [n for n in items if any(k in n for k in item_keys) and not any(e in n for e in skip)]


def is_restricted(recipe: dict, restrictions: list[str]) -> bool:
    """忌口（硬性）：菜名或任何食材、调料命中就排除"""
    title = recipe.get("title", "")
    items = [i["name"] for i in recipe["ingredients"]] + [s["name"] for s in recipe["seasonings"]]
    return any(_taste_hit(c, title, items) for c in map(clean_restriction, restrictions) if c)


def taste_score(recipe: dict, likes: list[str], dislikes: list[str]) -> tuple[float | None, list[str]]:
    """喜好加减分：(分数, 命中的喜欢词)；分数为 None 表示整道排除（菜名或主食材是不喜欢的）"""
    title = recipe.get("title", "")
    mains = [i["name"] for i in recipe["ingredients"] if not is_pantry(i["name"])]
    minors = [i["name"] for i in recipe["ingredients"] if is_pantry(i["name"])] + [s["name"] for s in recipe["seasonings"]]
    score = 0.0
    for term in dislikes:
        if _taste_hit(term, title, mains):
            return None, []
        if _taste_hit(term, "", minors):
            score -= TASTE_DISLIKE_MINOR
    liked, bonus = [], 0.0
    for term in likes:
        hits = _taste_hit(term, title, mains)
        if hits:
            liked.append(term)
            bonus += TASTE_LIKE_TITLE if hits == ["title"] else TASTE_LIKE_ITEM
    return score + min(bonus, TASTE_LIKE_CAP), liked


def match_recipes(
    available: list[dict],
    seasonings: list[str] | None = None,
    appliances: list[str] | None = None,
    time_limit_minutes: int | None = None,
    restrictions: list[str] | None = None,
    top_n: int = 3,
    likes: list[str] | None = None,
    dislikes: list[str] | None = None,
) -> list[dict]:
    """消库存匹配。

    available: [{"name","amount","unit"}]  已有主食材
    seasonings: ["盐","生抽",...]           已有调料
    appliances: ["平底锅",...]              厨房设备
    time_limit_minutes: 时间上限
    restrictions: ["香菜","花生","海鲜"]     忌口（硬性排除，菜名/调料也算；同义词、类别都会展开）
    likes / dislikes: ["西红柿","海鲜","麻婆豆腐"]  我喜欢吃 / 不喜欢吃（食材、类别或菜名）：
        喜欢的加分；不喜欢的是菜名或主食材 → 排除，只在调料里 → 扣分
    返回按匹配度排序的菜谱列表（含 matched/missing/missing_seasonings/score/liked）
    """
    restrictions = [c for c in (clean_restriction(r) for r in (restrictions or [])) if c]
    likes = [t.strip() for t in (likes or []) if t.strip()]
    dislikes = [t.strip() for t in (dislikes or []) if t.strip()]
    have_seasonings = {_norm(x) for x in (seasonings or [])}
    results = []

    for recipe in load_recipes():
        if is_restricted(recipe, restrictions):
            continue
        taste, liked = taste_score(recipe, likes, dislikes)
        if taste is None:
            continue

        # 常备调料：不参与覆盖率/缺失计算
        pantry_hits = [i["name"] for i in recipe["ingredients"] if is_pantry(i["name"])]
        real_ingredients = [i for i in recipe["ingredients"] if not is_pantry(i["name"])]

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
                if _name_match(have_name, need_name):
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
            if not s.get("optional") and have_seasonings and _norm(s["name"]) not in have_seasonings
        ]

        # 评分：覆盖率为主 + 库存消耗奖励，缺失主食材重罚（零缺失优先），时间短加分，缺设备扣分
        score = cover * 100 + len(matched) * 6 - len(missing) * 30 - len(missing_seasonings) * 5 - len(missing_appliances) * 8
        score += taste   # 喜好：喜欢的最多 +30（约等于少缺一样食材），不喜欢的配料扣分
        if time_limit_minutes:
            score += max(0, (time_limit_minutes - total_time)) * 0.5

        results.append({
            "recipe": recipe,
            "matched": matched,
            "missing": missing,
            "missing_seasonings": missing_seasonings,
            "missing_appliances": missing_appliances,
            "score": round(score, 1),
            "liked": liked,
        })

    results.sort(key=lambda r: (-r["score"], r["recipe"]["prep_time_minutes"] + r["recipe"]["cook_time_minutes"]))
    return results[:top_n]
