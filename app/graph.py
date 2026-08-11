"""LangGraph 状态机：Guardrail → MCP环境 → RAG → 规则引擎 → 反思 → 输出

对应 second/plan.txt 2.1 + 白皮书阶段二：
- Memory Checkpointer（MemorySaver，支持状态追溯）
- 反思节点（Self-Reflection）：口味重复/灶台冲突/营养失衡检查，发现硬伤自动换菜
"""
import json
from typing import TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph


class AgentState(TypedDict):
    user_input: str
    user_id: int | None
    mode: str                    # 'fridge' 消库存 | 'specify' 指定点菜
    env_context: dict            # MCP 环境注入（时间/天气/meal_type）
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


# ---------- 节点 ----------

def guardrail_node(state: AgentState) -> dict:
    """护栏 + 输入解析（复用 engine._parse_input）"""
    from app.engine import _parse_input
    try:
        parsed = _parse_input(state["user_input"])
    except Exception as e:
        return {"is_cooking_related": False,
                "refusal_reason": f"解析失败：{e}", "parsed_input": {},
                "available": [], "final_output": {"status": "refused", "message": "抱歉，没能理解您的意思"}}
    if not parsed.get("is_cooking_related", True):
        return {"is_cooking_related": False, "refusal_reason": parsed.get("refusal_reason", ""),
                "parsed_input": parsed, "available": []}
    return {"is_cooking_related": True, "parsed_input": parsed, "available": list(parsed.get("available", []))}


def mcp_env_node(state: AgentState) -> dict:
    """MCP 环境注入：时间/季节/时段/天气（静默）"""
    from app.envtools import build_env_context
    ctx = build_env_context()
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
        from app.rag import search
        query = state["user_input"]
        hits = search(query, k=5)
        return {"rag_hits": hits}
    except Exception:
        return {"rag_hits": []}


def rule_engine_node(state: AgentState) -> dict:
    """规则引擎匹配（权威）：现有 match_recipes 逻辑"""
    from app.fridge import get_fridge
    from app.recipes import match_recipes

    parsed = state["parsed_input"]
    available = list(state["available"])

    # 冰箱叠加
    fridge_used = []
    user_id = state.get("user_id")
    if user_id is not None:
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
    if env.get("is_quick_meal_recommended") and not time_limit:
        time_limit = 20

    # 候选池多取几个（供反思换菜）：top_n + 3
    top_n = state.get("top_n", 3)
    matched = match_recipes(
        available=available,
        seasonings=parsed.get("seasonings", []),
        appliances=parsed.get("appliances", []),
        time_limit_minutes=time_limit,
        restrictions=parsed.get("restrictions", []),
        top_n=top_n + 3,
    )
    # 已有调料标注
    have_seasonings = parsed.get("seasonings", [])
    for m in matched:
        m["_have_seasonings"] = have_seasonings

    # 新食材存回冰箱（下次推荐自动可用）
    if user_id is not None:
        try:
            from app.fridge import merge_available
            merge_available(user_id, parsed.get("available", []))
        except Exception:
            pass
    return {"matched": matched[:top_n], "candidates": matched,
            "fridge_used": fridge_used, "effective_time_limit": time_limit}


def _spice_level(recipe: dict) -> str:
    """菜谱辣度粗判（规则）"""
    spicy = ["辣椒", "辣", "豆瓣", "花椒", "麻", "剁椒", "泡椒", "藤椒", "胡椒"]
    text = recipe.get("title", "") + "".join(s.get("name", "") for s in recipe.get("seasonings", []))
    hits = [s for s in spicy if s in text]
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


def reflection_node(state: AgentState) -> dict:
    """自我反思：口味重复/灶台冲突/营养失衡（规则版，快且可靠）

    发现硬伤 → 从候选池换入替代菜
    """
    matched = list(state.get("matched", []))
    candidates = list(state.get("candidates", []))
    reflections = []
    changed = False

    # 候选池（不含已选）
    pool = [c for c in candidates if c["recipe"]["id"] not in {m["recipe"]["id"] for m in matched}]

    def swap(idx: int, reason: str) -> bool:
        nonlocal changed
        if pool:
            rep = pool.pop(0)
            reflections.append(f"⚡ 第{idx + 1}道 {matched[idx]['recipe']['title']} → {rep['recipe']['title']}（{reason}）")
            matched[idx] = rep
            changed = True
            return True
        return False

    # 1. 口味重复：≥2 道同辣度且都辣
    if len(matched) >= 2:
        spice = [_spice_level(m["recipe"]) for m in matched]
        if spice.count("辣") >= 2:
            for i in range(len(matched)):
                if spice[i] == "辣" and spice.count("辣") > 1 and swap(i, "口味重复，换一道不辣的"):
                    break

    # 2. 灶台冲突：≥2 道同设备
    if len(matched) >= 2:
        apps = [_appliance_key(m["recipe"]) for m in matched]
        from collections import Counter
        cnt = Counter(apps)
        for i in range(len(matched)):
            if cnt[apps[i]] >= 2 and apps[i] != "无" and swap(i, f"灶台冲突（{apps[i]}占用），换一道"):
                break

    # 3. 营养失衡：蛋白偏低（全部蛋白 < 15g/份）
    if len(matched) >= 2:
        proteins = [m["recipe"].get("nutrition_highlights", {}).get("protein_g", 0) for m in matched]
        if all(p < 15 for p in proteins) and pool:
            for i in range(len(matched)):
                if swap(i, "蛋白偏低，换一道高蛋白的"):
                    break

    # 已有调料重新标注（换菜后）
    have_seasonings = state.get("parsed_input", {}).get("seasonings", [])
    for m in matched:
        m["_have_seasonings"] = have_seasonings
    return {"matched": matched, "reflections": reflections, "_reflection_changed": changed}


def finalize_node(state: AgentState) -> dict:
    """组装输出（复用 assemble_output + 附加元信息）"""
    from app.prompts import assemble_output, build_summary
    from app.recipes import PANTRY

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
        "env_context": {k: v for k, v in state.get("env_context", {}).items() if k in ("time", "weather", "quick_hint")},
        "reflections": state.get("reflections", []),
        "rag_hits": [{"title": h.get("title"), "type": h.get("type")} for h in state.get("rag_hits", [])[:3]],
    }
    if state.get("_reflection_changed"):
        meta["reflection_note"] = "已自动优化搭配"
    # 3.4 伙食账本：给每道菜附成本（均价参考）
    try:
        from app.cost import recipe_cost
        for m in output.get("matched_recipes", []):
            c = recipe_cost(m)
            m["_cost"] = {"per_serving": c["per_serving"], "total": c["total_cost"]}
    except Exception:
        pass
    # 优化1.0：膳食平衡分 + 菜单口感平衡 + 季节平替
    try:
        from app.optimize import diet_score, seasonal_suggestion, texture_balance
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
        from app.fridge import get_fridge
        from app.optimize import urgent_fridge_items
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
    workflow.add_node("mcp_env", mcp_env_node)
    workflow.add_node("rag_search", rag_search_node)
    workflow.add_node("rule_engine", rule_engine_node)
    workflow.add_node("reflection", reflection_node)
    workflow.add_node("finalize", finalize_node)

    workflow.set_entry_point("guardrail")
    workflow.add_conditional_edges(
        "guardrail",
        lambda s: "mcp_env" if s.get("is_cooking_related") else END,
    )
    workflow.add_edge("mcp_env", "rag_search")
    workflow.add_edge("rag_search", "rule_engine")
    workflow.add_edge("rule_engine", "reflection")
    workflow.add_edge("reflection", "finalize")
    workflow.add_edge("finalize", END)

    memory = MemorySaver()
    return workflow.compile(checkpointer=memory)


_graph = None


def run_graph(user_input: str, user_id: int | None = None, top_n: int = 3,
              mode: str = "fridge", thread_id: str | None = None) -> dict:
    """运行状态机主入口"""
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
    }, config=config)
    if not result.get("is_cooking_related"):
        return {"status": "refused", "is_cooking_related": False,
                "message": result.get("refusal_reason", "抱歉，我只能回答做饭相关的问题"),
                "matched_recipes": []}
    return result.get("final_output") or {"status": "error", "message": "状态机异常"}


if __name__ == "__main__":
    import json as _j
    out = run_graph("我冰箱里有2个西红柿、3个鸡蛋、半块豆腐", user_id=0)
    print(_j.dumps({"status": out.get("status"),
                    "recipes": [m["title"] for m in out.get("matched_recipes", [])],
                    "reflections": out.get("_meta", {}).get("reflections", []),
                    "env": out.get("_meta", {}).get("env_context", {})}, ensure_ascii=False, indent=1))
