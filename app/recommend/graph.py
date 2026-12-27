"""推荐流水线（LangGraph 状态机）：Guardrail → 环境感知 → RAG → 规则引擎 → 规则校验(反思) → 输出

- 单轮推荐入口：run_graph()（/api/recommend，LLM 解析自由文本）
- 结构化入口：recommend_structured()（对话机器人的 recommend_recipes 工具，参数已由 LLM 抽取，不重复解析）
- 规则校验节点：口味重复/灶台冲突/营养失衡检查，发现硬伤从候选池自动换菜（规则实现，快且可解释）
- RAG 命中的菜谱会并入候选池（只要能用上现有食材）
- 使用者的长期偏好（忌口、不吃辣、我喜欢吃/不喜欢吃）在规则引擎节点套用，单轮推荐和对话推荐都一样
"""
import json
from typing import TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph


class AgentState(TypedDict):
    user_input: str
    user_id: int | None
    mode: str                    # 'fridge' 消库存 | 'specify' 指定点菜
    env_context: dict            # 环境感知注入（时间/天气/meal_type）
    is_cooking_related: bool
    refusal_reason: str
    parsed_input: dict           # LLM 解析结果（食材/调料/忌口/时间）
    available: list              # 可用食材（含冰箱叠加）
    top_n: int
    matched: list                # 规则引擎匹配结果
    candidates: list             # 候选池（含备选，供反思换菜）
    rag_hits: list               # RAG 语义检索补充
    reflections: list            # 反思结果
    final_output: dict
    use_fridge: bool             # 叠加冰箱库存
    save_to_fridge: bool         # 本次输入食材存回冰箱
    exclude_titles: list         # 「换一道」：排除的菜名
    no_spicy: bool               # 不要辣
    location: dict               # 使用者所在地 {city} 或 {lat, lon}（查天气）
    meal: str                    # 餐别 breakfast/lunch/dinner/late_night（使用者选的；空 = 不套餐别规则）


# ---------- 节点 ----------

def guardrail_node(state: AgentState) -> dict:
    """护栏 + 输入解析（复用 engine._parse_input）"""
    from app.recommend.engine import _parse_input
    try:
        parsed = _parse_input(state["user_input"])
    except Exception:  # noqa: BLE001 — 例外内容可能含模型服务的细节，只写 log，不回给使用者
        import logging
        logging.getLogger("uvicorn").exception("parse input failed")
        return {"is_cooking_related": False,
                "refusal_reason": "抱歉，暫時沒辦法解讀這段描述，請稍後再試，或換個說法", "parsed_input": {},
                "available": [], "final_output": {"status": "refused", "message": "抱歉，没能理解您的意思"}}
    if not parsed.get("is_cooking_related", True):
        return {"is_cooking_related": False, "refusal_reason": parsed.get("refusal_reason", ""),
                "parsed_input": parsed, "available": []}
    return {"is_cooking_related": True, "parsed_input": parsed, "available": list(parsed.get("available", []))}


def env_context_node(state: AgentState) -> dict:
    """环境感知注入：时间/季节/时段/天气（静默）"""
    from app.core.envtools import build_env_context
    ctx = build_env_context(**(state.get("location") or {}))
    # 快餐倾向：工作日午餐/早晨 → 建议快手菜
    time_c = ctx.get("time", {})
    period = time_c.get("period", "")
    weekday = time_c.get("weekday", "")
    quick = (weekday in ("周一", "周二", "周三", "周四", "周五") and period in ("早晨", "中午")) or period == "深夜"
    ctx["is_quick_meal_recommended"] = quick
    ctx["quick_hint"] = "工作日午间，推荐 20 分钟内快手菜" if quick else ""
    return {"env_context": ctx}


def rag_search_node(state: AgentState) -> dict:
    """RAG 语义检索：按输入描述检索相关菜谱/知识（补充候选）"""
    try:
        from app.retrieval.rag import search
        query = state["user_input"]
        hits = search(query, k=5)
        return {"rag_hits": hits}
    except Exception:
        return {"rag_hits": []}


def rule_engine_node(state: AgentState) -> dict:
    """规则引擎匹配（权威）：现有 match_recipes 逻辑"""
    from app.kitchen.fridge import get_fridge
    from app.recommend.recipes import match_recipes

    parsed = state["parsed_input"]
    available = list(state["available"])

    # 冰箱叠加
    fridge_used = []
    user_id = state.get("user_id")
    if user_id is not None and state.get("use_fridge", True):
        try:
            fridge_items = get_fridge(user_id)
            have_names = {a["name"] for a in available}
            for it in fridge_items:
                if it["name"] not in have_names:
                    available.append({"name": it["name"], "amount": it.get("amount", ""), "unit": it.get("unit", "")})
                    fridge_used.append(it["name"])
        except Exception:
            pass

    # 环境注入时间约束：快餐倾向 → 限制 20 分钟内
    time_limit = parsed.get("time_limit_minutes")
    env = state.get("env_context", {})
    from app.recommend.meals import apply_meal, meal_time_limit, normalize_meal
    meal = normalize_meal(state.get("meal"))
    if meal and not time_limit:
        time_limit = meal_time_limit(meal)          # 指定了餐别：用餐别的时间上限（晚餐不限）
    elif env.get("is_quick_meal_recommended") and not time_limit:
        time_limit = 20

    # 候选池多取几个（供反思换菜/排除）：top_n + 3 + 排除数
    top_n = state.get("top_n", 3)
    exclude = [t for t in (state.get("exclude_titles") or []) if t]
    restrictions = list(parsed.get("restrictions", []))
    no_spicy = state.get("no_spicy")
    likes, dislikes = [], []
    if user_id is not None:
        try:
            from app.kitchen.profile import get_profile
            profile = get_profile(user_id)
            restrictions += [r for r in profile["restrictions"] if r not in restrictions]
            no_spicy = no_spicy or profile["no_spicy"]
            likes, dislikes = profile["likes"], profile["dislikes"]
        except Exception:  # noqa: BLE001 — 读不到偏好就照一般推荐
            pass
    if no_spicy:
        restrictions += SPICY_WORDS
    matched = match_recipes(
        available=available,
        seasonings=parsed.get("seasonings", []),
        appliances=parsed.get("appliances", []),
        time_limit_minutes=time_limit,
        restrictions=restrictions,
        top_n=max(top_n + 3 + len(exclude) * 2, 40 if meal else 0),   # 有餐别要重新排序，候选多取一些
        likes=likes, dislikes=dislikes,
    )
    # RAG 补充：语义检索命中的菜谱，只要用得上现有食材也并入候选池（排在规则结果之后）
    rag_ids = [h.get("id") for h in state.get("rag_hits", []) if h.get("type") == "recipe" and h.get("id")]
    if rag_ids:
        have_ids = {m["recipe"]["id"] for m in matched}
        extra = match_recipes(available=available, seasonings=parsed.get("seasonings", []),
                              appliances=parsed.get("appliances", []), time_limit_minutes=time_limit,
                              restrictions=restrictions, top_n=10000, likes=likes, dislikes=dislikes)
        for m in extra:
            if m["recipe"]["id"] in rag_ids and m["recipe"]["id"] not in have_ids and not m["missing"][2:]:
                m["_from_rag"] = True
                matched.append(m)
    if exclude:
        matched = [m for m in matched
                   if not any(x in m["recipe"]["title"] or m["recipe"]["title"] in x for x in exclude)]
    matched = apply_meal(matched, meal)
    # 已有调料标注
    have_seasonings = parsed.get("seasonings", [])
    for m in matched:
        m["_have_seasonings"] = have_seasonings

    # 新食材存回冰箱（下次推荐自动可用）
    if user_id is not None and state.get("save_to_fridge", True):
        try:
            from app.kitchen.fridge import merge_available
            merge_available(user_id, parsed.get("available", []))
        except Exception:
            pass
    return {"matched": matched[:top_n], "candidates": matched,
            "fridge_used": fridge_used, "effective_time_limit": time_limit, "meal": meal or ""}


SPICY_WORDS = ["辣椒", "辣", "豆瓣", "花椒", "剁椒", "泡椒", "藤椒", "小米椒"]


def _spice_level(recipe: dict) -> str:
    """菜谱辣度粗判（规则）"""
    # 注意别用「麻」「胡椒」：会误伤芝麻油、白胡椒粉
    text = recipe.get("title", "") + "".join(s.get("name", "") for s in recipe.get("seasonings", []))
    hits = [s for s in SPICY_WORDS + ["麻辣"] if s in text]
    return "辣" if hits else "不辣"


def _appliance_key(recipe: dict) -> str:
    """设备占用（灶台冲突判断）"""
    apps = recipe.get("appliances_needed", []) or []
    if any("蒸" in a for a in apps):
        return "蒸"
    if any("炸" in a or "烤箱" in a or "空气炸" in a for a in apps):
        return "炸烤"
    if any("锅" in a or "炒" in a or "炖" in a or "煮" in a for a in apps):
        return "灶台"
    return "无"


# 单一设备同时只能做一道；燃气灶按家用双口炉计算
_APPLIANCE_CAPACITY = {"灶台": 2, "蒸": 1, "炸烤": 1}
_APPLIANCE_LABEL = {"灶台": "瓦斯炉", "蒸": "蒸锅", "炸烤": "烤箱/炸锅"}


def _protein(m: dict) -> float:
    return m["recipe"].get("nutrition_highlights", {}).get("protein_g", 0) or 0


def reflection_node(state: AgentState) -> dict:
    """规则校验（反思）：口味重复 / 设备冲突 / 蛋白不足 → 从候选池换菜

    换菜原则：从排名最后的开始换；替代菜必须真的解决该问题，且缺料不比被换掉的多。
    找不到合格替代就保留原菜（宁可不换，也不把能直接做的菜换成要去买的）。
    """
    from collections import Counter

    matched = list(state.get("matched", []))
    candidates = list(state.get("candidates", []))
    reflections = []
    changed = False
    pool = [c for c in candidates if c["recipe"]["id"] not in {m["recipe"]["id"] for m in matched}]

    def swap(idx: int, reason: str, ok) -> bool:
        nonlocal changed
        old = matched[idx]
        rep = next((c for c in pool if ok(c) and len(c["missing"]) <= len(old["missing"])), None)
        if rep is None:
            return False
        pool.remove(rep)
        reflections.append(f"{old['recipe']['title']} → {rep['recipe']['title']}（{reason}）")
        matched[idx] = rep
        changed = True
        return True

    if len(matched) >= 2:
        # 1. 口味重复：两道以上都辣 → 换掉排名较后的一道辣菜
        spice = [_spice_level(m["recipe"]) for m in matched]
        if spice.count("辣") >= 2:
            for i in reversed(range(len(matched))):
                if spice[i] == "辣" and swap(i, "口味重复，换一道不辣的",
                                             lambda c: _spice_level(c["recipe"]) == "不辣"):
                    break

        # 2. 设备冲突：超过设备同时可用的数量
        apps = [_appliance_key(m["recipe"]) for m in matched]
        cnt = Counter(apps)
        for i in reversed(range(len(matched))):
            key = apps[i]
            if key in _APPLIANCE_CAPACITY and cnt[key] > _APPLIANCE_CAPACITY[key]:
                if swap(i, f"{_APPLIANCE_LABEL[key]}不够用，换一道",
                        lambda c, k=key: _appliance_key(c["recipe"]) != k):
                    cnt[key] -= 1
                    break

        # 3. 营养失衡：整桌蛋白都偏低（每道 < 15g）→ 换进一道高蛋白
        #    宵夜、早餐本来就吃得轻，不为了蛋白质换成要另外买料的菜
        if state.get("meal") not in ("late_night", "breakfast") and all(_protein(m) < 15 for m in matched):
            for i in reversed(range(len(matched))):
                if swap(i, "蛋白质偏低，换一道高蛋白的", lambda c: _protein(c) >= 15):
                    break

    # 已有调料重新标注（换菜后）
    have_seasonings = state.get("parsed_input", {}).get("seasonings", [])
    for m in matched:
        m["_have_seasonings"] = have_seasonings
    return {"matched": matched, "reflections": reflections, "_reflection_changed": changed}


def finalize_node(state: AgentState) -> dict:
    """组装输出（复用 assemble_output + 附加元信息）"""
    from app.recommend.prompts import assemble_output, build_summary

    matched = state.get("matched", [])
    parsed = state.get("parsed_input", {})
    time_limit = state.get("effective_time_limit") or parsed.get("time_limit_minutes")
    summary = build_summary(matched, time_limit)
    output = assemble_output(matched, summary)
    output["status"] = "success"
    output["is_cooking_related"] = True

    # 附加：环境/反思/RAG 元信息
    meta = {
        "parsed_input": parsed,
        "matched_count": len(matched),
        "fridge_used": state.get("fridge_used", []),
        "env_context": {k: v for k, v in state.get("env_context", {}).items() if k in ("time", "weather", "location", "quick_hint")},
        "reflections": state.get("reflections", []),
        "rag_hits": [{"title": h.get("title"), "type": h.get("type")} for h in state.get("rag_hits", [])[:3]],
        "rag_added": [m["recipe"]["title"] for m in matched if m.get("_from_rag")],
    }
    if state.get("_reflection_changed"):
        meta["reflection_note"] = "已自动优化搭配"
    from app.recommend.meals import MEALS
    if state.get("meal") in MEALS:
        meta["meal"] = {"key": state["meal"], "label": MEALS[state["meal"]]["label"], "hint": MEALS[state["meal"]]["hint"]}
    # 优化1.0：膳食平衡分 + 菜单口感平衡 + 季节平替
    try:
        from app.recommend.optimize import diet_score, seasonal_suggestion, texture_balance
        for m in output.get("matched_recipes", []):
            ds = diet_score(m)
            m["_diet"] = {"score": ds["score"], "level": ds["level"]}
        meta["texture_balance"] = texture_balance(output.get("matched_recipes", []))
        month = state.get("env_context", {}).get("time", {}).get("month")
        ings = [i for m in output.get("matched_recipes", []) for i in (m.get("ingredients_used") or [])]
        meta["seasonal"] = seasonal_suggestion(ings, month or None)
    except Exception:
        pass
    # 优化1.0：临期食材提醒（保鲜衰减权重）
    try:
        from app.kitchen.fridge import get_fridge
        from app.recommend.optimize import urgent_fridge_items
        if state.get("user_id") is not None:
            urgent = urgent_fridge_items(get_fridge(state["user_id"]))
            if urgent:
                meta["urgent_fridge"] = [
                    {"name": u["name"], "days_left": max(0, int((u.get("expire_at") - __import__("time").time()) / 86400))}
                    for u in urgent[:3]]
    except Exception:
        pass
    output["_meta"] = meta
    return {"final_output": output}


# ---------- 图构建 ----------

def build_cooking_agent_graph():
    workflow = StateGraph(AgentState)

    workflow.add_node("guardrail", guardrail_node)
    workflow.add_node("env_context", env_context_node)
    workflow.add_node("rag_search", rag_search_node)
    workflow.add_node("rule_engine", rule_engine_node)
    workflow.add_node("reflection", reflection_node)
    workflow.add_node("finalize", finalize_node)

    workflow.set_entry_point("guardrail")
    workflow.add_conditional_edges(
        "guardrail",
        lambda s: "env_context" if s.get("is_cooking_related") else END,
    )
    workflow.add_edge("env_context", "rag_search")
    workflow.add_edge("rag_search", "rule_engine")
    workflow.add_edge("rule_engine", "reflection")
    workflow.add_edge("reflection", "finalize")
    workflow.add_edge("finalize", END)

    memory = MemorySaver()
    return workflow.compile(checkpointer=memory)


_graph = None


def run_graph(user_input: str, user_id: int | None = None, top_n: int = 3,
              mode: str = "fridge", thread_id: str | None = None, save_to_fridge: bool = True,
              location: dict | None = None, use_fridge: bool = True, meal: str | None = None) -> dict:
    """运行状态机主入口

    save_to_fridge：把这次输入里解析出的食材存回冰箱。「用冰箱的食材推荐」时文字列的是冰箱原有的东西，
    要传 False，否则同样的食材会再加一次（数量翻倍）
    """
    global _graph
    if _graph is None:
        _graph = build_cooking_agent_graph()
    config = {"configurable": {"thread_id": thread_id or f"u{user_id or 0}"}}
    result = _graph.invoke({
        "user_input": user_input,
        "user_id": user_id,
        "mode": mode,
        "top_n": top_n,
        "is_cooking_related": True,
        "refusal_reason": "",
        "parsed_input": {},
        "available": [],
        "matched": [],
        "candidates": [],
        "rag_hits": [],
        "reflections": [],
        "env_context": {},
        "final_output": {},
        "use_fridge": use_fridge,
        "save_to_fridge": save_to_fridge,
        "exclude_titles": [],
        "no_spicy": False,
        "location": location or {},
        "meal": meal or "",
    }, config=config)
    if not result.get("is_cooking_related"):
        return {"status": "refused", "is_cooking_related": False,
                "message": result.get("refusal_reason", "抱歉，我只能回答做饭相关的问题"),
                "matched_recipes": []}
    return result.get("final_output") or {"status": "error", "message": "状态机异常"}


def recommend_structured(parsed: dict, user_id: int | None = None, top_n: int = 3,
                         query: str = "", use_fridge: bool = True, save_to_fridge: bool = False,
                         exclude_titles: list | None = None, no_spicy: bool = False,
                         location: dict | None = None, meal: str | None = None) -> dict:
    """结构化推荐（对话工具用）：跳过 LLM 解析，依序执行 环境 → RAG → 规则 → 校验 → 输出 节点"""
    state: dict = {
        "user_input": query, "user_id": user_id, "mode": "fridge", "top_n": top_n,
        "is_cooking_related": True, "refusal_reason": "",
        "parsed_input": parsed, "available": list(parsed.get("available", [])),
        "matched": [], "candidates": [], "rag_hits": [], "reflections": [],
        "env_context": {}, "final_output": {},
        "use_fridge": use_fridge, "save_to_fridge": save_to_fridge,
        "exclude_titles": exclude_titles or [], "no_spicy": no_spicy,
        "location": location or {}, "meal": meal or "",
    }
    for node in (env_context_node, rag_search_node if query else None,
                 rule_engine_node, reflection_node, finalize_node):
        if node is not None:
            state.update(node(state))
    return state["final_output"]


if __name__ == "__main__":
    import json as _j
    out = run_graph("我冰箱里有2个西红柿、3个鸡蛋、半块豆腐", user_id=0)
    print(_j.dumps({"status": out.get("status"),
                    "recipes": [m["title"] for m in out.get("matched_recipes", [])],
                    "reflections": out.get("_meta", {}).get("reflections", []),
                    "env": out.get("_meta", {}).get("env_context", {})}, ensure_ascii=False, indent=1))
