"""对话机器人的工具集：把既有功能包成 LLM 可调用的工具（tool calling）

每个工具回传 (content, artifact)：
- content：给 LLM 看的精简结果（已转台湾用语），LLM 据此组织回答，不自己编造菜谱/价格
- artifact：给前端渲染的完整资料卡片 {"type": ..., "data": ...}（菜谱卡、购物清单、来源…）

工具参数来自 LLM（可能是台湾繁体用语），进函数前一律 to_internal() 正规化成内部标准名。
user_id 透过 RunnableConfig 注入，不暴露在工具 schema 里。
"""
import json

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from app.core.locale_tw import display_json, to_display, to_internal


class IngredientIn(BaseModel):
    name: str = Field(description="食材名，例如 番茄、雞蛋、高麗菜")
    amount: str = Field(default="", description="數量，例如 2、300、半")
    unit: str = Field(default="", description="單位，例如 個、g、顆、把")
    shelf_days: int | None = Field(default=None, ge=0, le=3650,
                                   description="還能放幾天（使用者說了到期日才填，例如「牛奶到 10/30」），沒說就不填")


def _uid(config: RunnableConfig) -> int:
    return int((config or {}).get("configurable", {}).get("user_id", 0))


def _norm_list(items) -> list:
    return [to_internal(str(x)).strip() for x in (items or []) if str(x).strip()]


def _brief_recipe(r: dict) -> dict:
    """推荐/查询结果 → 给 LLM 的一行摘要（不含完整步骤，节省 token）"""
    missing = [i["name"] for i in r.get("ingredients_used", []) if not i.get("is_existing")]
    return {
        "recipe_id": r["id"], "title": r["title"],
        "minutes": (r.get("prep_time_minutes") or 0) + (r.get("cook_time_minutes") or 0),
        "difficulty": r.get("difficulty", ""),
        "missing": missing or "無，可直接做",
        **({"matches_your_likes": r["_liked"]} if r.get("_liked") else {}),
    }


def _fridge_names(user_id: int) -> set[str]:
    from app.kitchen.fridge import get_fridge
    return {i["name"] for i in get_fridge(user_id)}


def _load_annotated(recipe_ids: list[str], user_id: int) -> list[dict]:
    from app.recommend.engine import annotate_recipe
    from app.recommend.recipes import get_recipe
    have = _fridge_names(user_id)
    out = []
    for rid in recipe_ids or []:
        rec = get_recipe(str(rid).strip())
        if rec:
            out.append(annotate_recipe(rec, have))
    return out


def _uses(recipe: dict, names: list[str]) -> list[str]:
    """這道菜用到了使用者說的哪些食材（與 match_recipes 相同的比對規則）"""
    from app.recommend.recipes import _family, _name_match, _norm, is_pantry
    needs = [_norm(i["name"]) for i in recipe.get("ingredients_used", []) if not is_pantry(i["name"])]

    def same(have: str, need: str) -> bool:
        return _name_match(have, need) or bool(_family(need)) and _family(have) == _family(need)
    return [n for n in names if any(same(_norm(n), need) for need in needs)]


RELAXED_MINUTES = 240   # 放寬「依時段自動套用的時間上限」時使用


# ---------- 推荐与查询 ----------

@tool(response_format="content_and_artifact", parse_docstring=True)
def recommend_recipes(
    config: RunnableConfig,
    ingredients: list[IngredientIn] | None = None,
    use_fridge: bool = True,
    time_limit_minutes: int | None = None,
    restrictions: list[str] | None = None,
    no_spicy: bool = False,
    exclude_titles: list[str] | None = None,
    request_text: str = "",
    top_n: int = 3,
    meal: str = "",
):
    """依照使用者手邊的食材（加上冰箱庫存）推薦能做的菜，優先「不用再買就能做」與快過期的食材。
    使用者想換菜（「換一道」「不要這個」）時，把不要的菜名放進 exclude_titles 再呼叫一次。

    Args:
        ingredients: 這次對話中使用者提到手邊有的食材（冰箱裡已有的不用重複列）
        use_fridge: 是否把冰箱庫存一起算進去
        time_limit_minutes: 時間限制（分鐘），沒提就不填
        restrictions: 忌口或過敏食材，例如 ["香菜", "花生"]
        no_spicy: 使用者說不要辣時設為 true
        exclude_titles: 要排除的菜名（換一道時用）
        request_text: 使用者原始需求的一句話描述（用來做語意檢索，例如「想喝熱湯」）
        top_n: 推薦幾道，預設 3
        meal: 這一餐是哪一餐：breakfast（早餐）、lunch（午餐）、dinner（晚餐）、late_night（宵夜）。使用者提到早餐／午餐／晚餐／宵夜（例如「用今天剩下的做個宵夜」）就填；沒提就不填，系統會用介面上選的時段
    """
    from app.recommend.graph import recommend_structured
    from app.kitchen.profile import get_profile
    from app.intake.sanitize import sanitize_parsed

    uid = _uid(config)
    profile = get_profile(uid)
    parsed = sanitize_parsed({
        "available": [{"name": to_internal(i.name), "amount": i.amount, "unit": to_internal(i.unit)}
                      for i in (ingredients or [])],
        "seasonings": [], "appliances": profile.get("appliances", []),
        "restrictions": _norm_list(restrictions) + profile.get("restrictions", []),
    })
    if not parsed["available"] and not use_fridge:
        return "沒有可用食材：請使用者說說手邊有什麼，或允許使用冰箱庫存。", None

    # 使用者说「我有…」的食材记进冰箱（与 /api/recommend 行为一致），之后列清单/扣库存才对得上；可撤销
    saved = []
    if parsed["available"]:
        from app.kitchen.fridge import get_fridge, note_available
        from app.kitchen.history import log_operation
        before = get_fridge(uid)
        saved = note_available(uid, parsed["available"])
        if saved:
            log_operation(uid, "chat_save", "對話記錄食材：" + "、".join(saved), before, get_fridge(uid))

    from app.recommend.meals import meal_label, normalize_meal
    conf = (config or {}).get("configurable", {})
    meal_key = normalize_meal(meal) or normalize_meal(conf.get("meal"))
    wanted = max(1, min(int(top_n or 3), 5))
    stated = [a["name"] for a in parsed["available"]]

    def search_recipes(limit: int | None) -> dict:
        return recommend_structured(
            {**parsed, "time_limit_minutes": limit}, user_id=uid, top_n=wanted, query=to_internal(request_text),
            use_fridge=use_fridge, save_to_fridge=False,
            exclude_titles=_norm_list(exclude_titles), no_spicy=no_spicy or profile.get("no_spicy", False),
            location=conf.get("location"), meal=meal_key)

    def used(result: dict) -> set[str]:
        return {n for r in result.get("matched_recipes", []) for n in _uses(r, stated)}

    out = search_recipes(time_limit_minutes)
    relaxed = False
    # 使用者沒提時間時，流程會依時段（平日中午、深夜）自動限 20 分鐘；因此用不到使用者的食材就放寬再找一次
    if not time_limit_minutes and not meal_key and (not out.get("matched_recipes") or set(stated) - used(out)):
        wider = search_recipes(RELAXED_MINUTES)
        if wider.get("matched_recipes") and (not out.get("matched_recipes") or len(used(wider)) > len(used(out))):
            out, relaxed = wider, True
    recipes = out.get("matched_recipes", [])
    meta = out.get("_meta", {})
    if not recipes:
        return ("菜譜庫找不到符合條件的菜。這是完整搜尋的結果，換參數重查不會不同；"
                "請直接告訴使用者，並建議補充食材、放寬時間或忌口條件。"), None
    unused = [n for n in stated if n not in used(out)]
    notes = []
    if relaxed:
        notes.append("為了用上使用者的食材，已放寬時間，請提醒需要的分鐘數。")
    if unused or len(recipes) < wanted:
        notes.append("這已經是菜譜庫最接近的結果，換參數重查不會更好；沒用到的食材請直接告訴使用者。")
    content = {
        "recipes": [{**_brief_recipe(r), **({"uses": _uses(r, stated)} if stated else {})} for r in recipes],
        **({"unused_ingredients": unused} if unused else {}),
        **({"note": "".join(notes)} if notes else {}),
        "auto_adjustments": meta.get("reflections", []),
        "fridge_used": meta.get("fridge_used", []),
        "saved_to_fridge": saved,
        "expiring_soon": meta.get("urgent_fridge", []),
        "environment_hint": (meta.get("env_context") or {}).get("quick_hint", ""),
        **({"meal": meta["meal"]["hint"]} if meta.get("meal") else {}),
        "texture_balance": (meta.get("texture_balance") or {}).get("note", ""),
    }
    return display_json(content), {"type": "recipes", "data": out}


@tool(response_format="content_and_artifact", parse_docstring=True)
def find_recipe(dish_name: str, config: RunnableConfig):
    """使用者指定想吃某道菜時，查菜譜庫裡的做法，並對照冰箱列出還缺哪些食材。

    Args:
        dish_name: 菜名，例如 麻婆豆腐、三杯雞
    """
    from app.recommend.engine import specify
    uid = _uid(config)
    out = specify(to_internal(dish_name), user_id=uid)
    if out.get("status") == "not_found":
        # 菜名找不到 → 语意检索相近的菜，让 LLM 提供替代选项
        try:
            from app.retrieval.rag import search
            similar = [h["title"] for h in search(to_internal(dish_name), k=5, type_filter="recipe")]
        except Exception:  # noqa: BLE001 — 索引未建立时退化为无建议
            similar = []
        return display_json({"found": False, "similar_dishes": similar}), None
    content = {"found": True, "recipes": [_brief_recipe(r) for r in out["matched_recipes"]],
               "missing_total": [m["name"] for m in out.get("missing", [])]}
    return display_json(content), {"type": "recipes", "data": out}


@tool(response_format="content_and_artifact", parse_docstring=True)
def get_recipe_steps(recipe_id: str, config: RunnableConfig):
    """取得某道菜的完整食材與步驟（使用者問「第二道怎麼做」「要煮多久」時用）。
    recipe_id 從先前工具結果裡找。

    Args:
        recipe_id: 菜譜 id，例如 recipe_123
    """
    recs = _load_annotated([recipe_id], _uid(config))
    if not recs:
        return f"找不到 recipe_id={recipe_id}", None
    r = recs[0]
    content = {
        "title": r["title"], "servings": r.get("servings"),
        "ingredients": [f"{i['name']}{i['amount']}{i['unit']}{'' if i['is_existing'] else '（缺）'}"
                        for i in r["ingredients_used"]],
        "seasonings": [f"{s['name']}{s['amount']}{s['unit']}" for s in r["seasonings"]],
        "steps": [f"{s['step_number']}. {s.get('title', '')}：{s['instruction']}"
                  + (f"（計時 {s['timer_seconds'] // 60} 分鐘）" if s.get("timer_seconds") else "")
                  + (f" 小撇步：{s['tip']}" if s.get("tip") else "")
                  for s in r["steps"]],
    }
    return display_json(content), {"type": "recipe_detail", "data": {"matched_recipes": [r]}}


@tool(response_format="content_and_artifact", parse_docstring=True)
def search_cooking_knowledge(question: str):
    """查廚藝知識庫（刀工、食材處理、火候、醬汁、宴客配菜…）回答做菜技巧問題。
    回答時引用來源編號，例如〔1〕。

    Args:
        question: 使用者的問題，例如「苦瓜怎麼去苦」「牛肉怎麼切才嫩」
    """
    from app.retrieval.knowledge import load_knowledge
    q = to_internal(question)
    full = {k.get("title", ""): k.get("content", "") for k in load_knowledge()}
    hits = []
    try:
        from app.retrieval.rag import search
        # 技巧类优先（knowledge/substitution），再补相关菜谱；按 id/标题去重
        seen, hits = set(), []
        for h in search(q, k=3, type_filter="knowledge") + search(q, k=3):
            key = h.get("id") or h.get("title")
            if key not in seen and (h.get("score") is None or h["score"] < 0.45):
                seen.add(key)
                hits.append(h)
        hits = hits[:4]
    except Exception:  # noqa: BLE001 — 向量索引不可用时退回关键词搜索
        hits = []
    if not hits:
        from app.retrieval.knowledge import search as kw_search
        hits = [{"type": "knowledge", "title": k.get("title", ""), "content": k.get("content", "")}
                for k in kw_search(q, limit=3)]
    sources = []
    for h in hits:
        text = full.get(h.get("title", ""), "") if h.get("type") == "knowledge" else ""
        sources.append({"type": h.get("type", ""), "title": h.get("title", ""),
                        "recipe_id": h.get("id") or None,
                        "text": (text or h.get("content", ""))[:600]})
    if not sources:
        return "知識庫沒有相關資料。", None
    content = [{"ref": i + 1, **{k: v for k, v in s.items() if v}} for i, s in enumerate(sources)]
    return display_json(content), {"type": "sources", "data": sources}


@tool(response_format="content_and_artifact", parse_docstring=True)
def rescue_dish(problem: str):
    """做菜翻車救援：太鹹、太辣、太淡、燒焦、沒熟、湯太稀、肉太老…給出補救方法。

    Args:
        problem: 問題描述，例如「湯太鹹了」
    """
    from app.recommend.optimize import rescue_suggestion
    res = rescue_suggestion(to_internal(problem))
    return display_json(res), {"type": "rescue", "data": res}


@tool(response_format="content_and_artifact", parse_docstring=True)
def find_substitute(ingredient: str):
    """查某個食材或調味料沒有時可以用什麼代替。

    Args:
        ingredient: 食材名，例如 米酒、蠔油、太白粉
    """
    from app.retrieval.rag import get_substitution
    name = to_internal(ingredient)
    sub = get_substitution(name)
    if not sub:
        try:
            from app.retrieval.rag import search
            hits = search(f"没有{name} 用什么代替", k=2, type_filter="substitution")
        except Exception:  # noqa: BLE001
            hits = []
        if not hits:
            return f"代換字典沒有「{ingredient}」的資料。", None
        sub = {"hint": hits[0]["content"]}
    data = {"name": name, **sub}
    return display_json(data), {"type": "substitute", "data": data}


# ---------- 冰箱与长期偏好 ----------

@tool(response_format="content_and_artifact")
def view_fridge(config: RunnableConfig):
    """查看冰箱目前的庫存與剩幾天到期。"""
    import time

    from app.kitchen.fridge import get_fridge
    items = get_fridge(_uid(config))
    brief = [{"name": i["name"], "amount": f"{i['amount']}{i['unit']}",
              "days_left": max(0, int((i["expire_at"] - time.time()) / 86400))} for i in items]
    return display_json(brief or "冰箱是空的"), {"type": "fridge", "data": {"items": items}}


@tool(response_format="content_and_artifact", parse_docstring=True)
def update_fridge(config: RunnableConfig, add: list[IngredientIn] | None = None,
                  remove: list[str] | None = None):
    """新增或移除冰箱裡的食材（例如使用者說「我買了一盒雞蛋」「豆腐用完了」，或確認照片辨識結果後）。
    會記錄操作，可以用 undo_last_action 撤銷。

    Args:
        add: 要放進冰箱的食材
        remove: 要從冰箱移除的食材名
    """
    from app.kitchen.fridge import add_item, get_fridge, remove_item
    from app.kitchen.history import log_operation
    uid = _uid(config)
    before = get_fridge(uid)
    added, removed = [], []
    for i in add or []:
        name = to_internal(i.name).strip()
        if name and name != "未知食材":
            add_item(uid, name, i.amount or 1, to_internal(i.unit) or "份", i.shelf_days)
            added.append(name)
    for n in _norm_list(remove):
        remove_item(uid, n)
        removed.append(n)
    after = get_fridge(uid)
    if not added and not removed:
        return "沒有變更。", None
    detail = "對話更新冰箱：" + "、".join([f"+{a}" for a in added] + [f"-{r}" for r in removed])
    log_operation(uid, "chat_update", detail, before, after)
    content = {"added": added, "removed": removed, "fridge_now": [i["name"] for i in after], "undo": "可撤銷"}
    return display_json(content), {"type": "fridge", "data": {"items": after, "undo": True}}


@tool(response_format="content_and_artifact", parse_docstring=True)
def mark_dish_cooked(recipe_id: str, config: RunnableConfig):
    """使用者做完一道菜後，依菜譜用量扣減冰箱庫存，並產生烹飪戰報（省多少錢）。
    這會修改庫存，呼叫前必須先得到使用者明確同意。

    Args:
        recipe_id: 菜譜 id
    """
    from app.kitchen.fridge import consume, get_fridge
    from app.kitchen.history import log_operation
    from app.recommend.optimize import cook_report
    from app.recommend.recipes import get_recipe
    uid = _uid(config)
    rec = get_recipe(recipe_id)
    if rec is None:
        return f"找不到 recipe_id={recipe_id}", None
    before = get_fridge(uid)
    res = consume(uid, rec)
    log_operation(uid, "consume", f"做完「{rec['title']}」扣減庫存", before, get_fridge(uid))
    report = cook_report(rec, res["consumed"], res["removed"])
    content = {"consumed": res["consumed"], "used_up": [r["name"] for r in res["removed"]],
               "report": report["cheer"], "undo": "可撤銷"}
    return display_json(content), {"type": "cook_report", "data": {**report, "undo": True}}


@tool
def undo_last_action(config: RunnableConfig) -> str:
    """撤銷上一次冰箱變更（新增/移除/扣庫存/清空）。"""
    from app.kitchen.history import undo
    res = undo(_uid(config))
    if res is None:
        return "沒有可以撤銷的操作。"
    return to_display(f"已撤銷：{res['detail']}")


@tool(parse_docstring=True)
def update_preferences(config: RunnableConfig, restrictions: list[str] | None = None,
                       remove_restrictions: list[str] | None = None,
                       no_spicy: bool | None = None, household_size: int | None = None,
                       appliances: list[str] | None = None, likes: list[str] | None = None,
                       dislikes: list[str] | None = None, remove_tastes: list[str] | None = None) -> str:
    """記住使用者的長期飲食偏好（之後每次推薦都會自動套用）。
    只有使用者表達長期習慣時才用（「我不吃牛」「我對蝦過敏」「家裡三個人」「我只有電鍋」「我很愛吃番茄」「我不喜歡苦瓜」），一次性的需求不要存。
    過敏、宗教或健康因素「不能吃」的放 restrictions（完全排除）；只是口味「不喜歡」的放 dislikes。

    Args:
        restrictions: 新增的長期忌口/過敏食材
        remove_restrictions: 要取消的忌口
        no_spicy: 是否長期不吃辣
        household_size: 家裡幾個人吃飯
        appliances: 家裡有的廚具（電鍋、氣炸鍋、瓦斯爐…）
        likes: 新增「我喜歡吃」的食材、類別或菜名（例如 番茄、海鮮、麻婆豆腐），推薦時優先
        dislikes: 新增「我不喜歡吃」的食材、類別或菜名，推薦時避開
        remove_tastes: 要取消的喜歡／不喜歡標註
    """
    from app.core.locale_tw import normalize_appliance
    from app.kitchen.profile import adjust_tastes, update_profile
    uid = _uid(config)
    p = update_profile(
        uid, add_restrictions=_norm_list(restrictions),
        remove_restrictions=_norm_list(remove_restrictions), no_spicy=no_spicy,
        household_size=household_size,
        appliances=[normalize_appliance(a) for a in appliances] if appliances is not None else None)
    if likes or dislikes or remove_tastes:
        p = adjust_tastes(uid, like=_norm_list(likes), dislike=_norm_list(dislikes), remove=_norm_list(remove_tastes))
    return "已記住：" + display_json(p)


# ---------- 采买与花费 ----------

@tool(response_format="content_and_artifact", parse_docstring=True)
def make_shopping_list(recipe_ids: list[str], config: RunnableConfig):
    """把選定的菜還缺的食材合併成購物清單（依市場區域分類）。

    Args:
        recipe_ids: 要做的菜的 recipe_id 列表
    """
    from app.kitchen.shopping import generate_shopping_list, save_history
    uid = _uid(config)
    recs = _load_annotated(recipe_ids, uid)
    if not recs:
        return "找不到這些菜譜。", None
    res = generate_shopping_list(recs)
    save_history(uid, recs, res)
    content = {"summary": res["summary"],
               "items": [f"{it['name']} {it['amount']}{it['unit']}" for c in res["categories"] for it in c["items"]]}
    return display_json(content), {"type": "shopping_list", "data": res}


# ---------- 對話互動 ----------

MAX_CHOICES = 5


@tool(response_format="content_and_artifact", parse_docstring=True)
def offer_choices(question: str, options: list[str]):
    """在你的訊息下方顯示可以點的選項按鈕，讓使用者點一下就回答。
    用在：關鍵資訊不夠、需要先問清楚（例如冰箱是空的又沒說有什麼食材、要做幾人份）；
    或請使用者在幾個明確選項中挑一個（例如要做哪一道、要不要扣庫存）。
    呼叫後只要用一句話問同一個問題，不要把選項重列一遍，也不要再呼叫其他工具，等使用者回答。

    Args:
        question: 要問使用者的問題，例如「今天幾個人吃？」
        options: 2–5 個簡短選項，每個 12 字以內，例如 ["1 人", "2 人", "3–4 人", "5 人以上"]
    """
    opts = []
    for o in options or []:
        o = str(o).strip()[:20]
        if o and o not in opts:
            opts.append(o)
    opts = opts[:MAX_CHOICES]
    if len(opts) < 2:
        return "選項至少要兩個；這次請直接用文字問使用者。", None
    data = {"question": to_display(question.strip()[:60]), "options": [to_display(o) for o in opts]}
    return ("已在你的訊息下方顯示選項按鈕。現在用一句話提問，不要重列選項、不要再呼叫其他工具，等使用者回答。",
            {"type": "choices", "data": data})


TOOLS = [
    recommend_recipes, find_recipe, get_recipe_steps, search_cooking_knowledge,
    rescue_dish, find_substitute, view_fridge, update_fridge, mark_dish_cooked,
    undo_last_action, update_preferences, make_shopping_list, offer_choices,
]

__all__ = ["TOOLS", "IngredientIn"]

if __name__ == "__main__":
    for t in TOOLS:
        print(t.name, json.dumps(t.args, ensure_ascii=False)[:120])
