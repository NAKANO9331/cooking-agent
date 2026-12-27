"""消库存推荐引擎：两段式（LLM 解析输入 → 规则匹配 → 规则组装输出）

- 输入解析用 LLM（自由文本 → 结构化）
- 菜谱匹配与输出组装用规则引擎（可靠、可解释、无幻觉）
- 配置复用 .env：CHAT_API_KEY 等（与博客版一致）
"""
import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

from app.recommend.prompts import INPUT_PARSE_PROMPT, assemble_output, build_summary
from app.recommend.recipes import match_recipes
from app.intake.sanitize import sanitize_parsed

_llm = None


def get_llm():
    """OpenAI 兼容对话模型（DeepSeek 默认，可配智谱 fallback）"""
    global _llm
    if _llm is None:
        from langchain_openai import ChatOpenAI
        _llm = ChatOpenAI(
            model=os.getenv("CHAT_MODEL", "deepseek-chat"),
            api_key=os.getenv("CHAT_API_KEY", ""),
            base_url=os.getenv("CHAT_BASE_URL", "https://api.deepseek.com/v1"),
            temperature=0.2,
            max_tokens=2000,
            timeout=60,
        )
    return _llm


def _parse_input(text: str) -> dict:
    """LLM 解析用户输入 → 结构化 JSON（含护栏判断）；失败时回退空结构

    返回 {is_cooking_related, refusal_reason, available, seasonings, ...}
    """
    resp = get_llm().invoke([
        ("system", INPUT_PARSE_PROMPT),
        ("human", f"【用户输入】\n{text}"),
    ])
    content = resp.content if hasattr(resp, "content") else str(resp)
    parsed = _extract_json(content)
    if not parsed:
        parsed = {}
    # 护栏：非做饭问题直接拒绝
    if parsed.get("is_cooking_related") is False:
        return {
            "is_cooking_related": False,
            "refusal_reason": parsed.get("refusal_reason") or "抱歉，我是冰箱清库存的料理助理，只能为您提供烹饪、菜谱推荐和食材管理方面的帮助。",
            "available": [], "seasonings": [], "appliances": [],
            "time_limit_minutes": None, "restrictions": [],
        }
    out = {
        "is_cooking_related": True,
        "refusal_reason": "",
        # 清洗管道：过滤乱码 + 规范化单位（sanitize_ingredient）
        **sanitize_parsed({
            "available": parsed.get("available", []),
            "seasonings": parsed.get("seasonings", []),
            "appliances": parsed.get("appliances", []),
            "restrictions": parsed.get("restrictions", []),
        }),
        "time_limit_minutes": parsed.get("time_limit_minutes"),
    }
    # 「我不吃番茄」偶尔会被解析成「有番茄」：忌口的东西不算现有食材，也不会被存进冰箱
    from app.recommend.recipes import clean_restriction, food_keys
    out["restrictions"] = [c for c in map(clean_restriction, out["restrictions"]) if c]
    banned = {k for r in out["restrictions"] for k in food_keys(r)[1]}
    out["available"] = [a for a in out["available"] if not any(k in a["name"] for k in banned)]
    return out


def _extract_json(text: str) -> dict | None:
    """提取 JSON（容忍 ```json 包裹和前后缀）"""
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                return None
        return None


def recommend(text: str, top_n: int = 3, user_id: int | None = None,
              use_fridge: bool = True, save_to_fridge: bool = True) -> dict:
    """消库存推荐主入口。text: 用户自由文本。返回 2.txt Schema 输出。

    - user_id: 传入后自动叠加冰箱库存（use_fridge），并把本次食材存回冰箱（save_to_fridge）
    - 非做饭提问 → 返回 {"status": "refused", ...}（Guardrail 护栏）
    """
    if not text or not text.strip():
        raise ValueError("输入不能为空")

    parsed = _parse_input(text)
    if not parsed.get("is_cooking_related", True):
        return {"status": "refused", "is_cooking_related": False,
                "message": parsed["refusal_reason"], "matched_recipes": []}
    # 副本：冰箱叠加不污染 parsed["available"]（否则 merge 会把库存再存一遍，导致数量翻倍）
    available = list(parsed["available"])
    if not available:
        raise ValueError("没有解析到食材，请描述一下冰箱里有什么（如：2个西红柿、3个鸡蛋）")

    # 冰箱库存叠加
    fridge_used = []
    if user_id is not None and use_fridge:
        from app.kitchen.fridge import get_fridge
        fridge_items = get_fridge(user_id)
        if fridge_items:
            # 库存中与本次输入不重复的食材加入可用列表
            have_names = {a["name"] for a in available}
            for it in fridge_items:
                if it["name"] not in have_names:
                    available.append({"name": it["name"], "amount": it.get("amount", ""), "unit": it.get("unit", "")})
                    fridge_used.append(it["name"])

    likes, dislikes = [], []
    if user_id is not None:
        from app.kitchen.profile import get_profile
        profile = get_profile(user_id)
        likes, dislikes = profile["likes"], profile["dislikes"]
    matched = match_recipes(
        available=available,
        seasonings=parsed["seasonings"],
        appliances=parsed["appliances"],
        time_limit_minutes=parsed["time_limit_minutes"],
        restrictions=parsed["restrictions"],
        top_n=top_n,
        likes=likes, dislikes=dislikes,
    )
    # 把已有调料传给组装器（用于 is_existing 标注）
    for m in matched:
        m["_have_seasonings"] = parsed["seasonings"]

    summary = build_summary(matched, parsed["time_limit_minutes"])
    output = assemble_output(matched, summary)
    output["status"] = "success"
    output["is_cooking_related"] = True
    output["_meta"] = {
        "parsed_input": parsed,
        "matched_count": len(matched),
        "fridge_used": fridge_used,
    }

    # 新食材存回冰箱（下次推荐自动可用）
    if user_id is not None and save_to_fridge:
        from app.kitchen.fridge import merge_available
        merge_available(user_id, parsed["available"])
        output["_meta"]["saved_to_fridge"] = True

    return output


def annotate_recipe(rec: dict, have_names: set[str]) -> dict:
    """完整菜谱 → 前端卡片格式：逐项标注食材是否已有（常备调料视为已有，别名归一比对）"""
    from app.recommend.recipes import _norm, is_pantry
    have_norm = {_norm(n) for n in have_names}
    ingredients_used = []
    for item in rec["ingredients"]:
        name = item["name"]
        if is_pantry(name):
            ingredients_used.append({**item, "is_existing": True, "note": "常备调料"})
        elif name in have_names or _norm(name) in have_norm:
            ingredients_used.append({**item, "is_existing": True})
        else:
            ingredients_used.append({**item, "is_existing": False, "note": "缺少，建议购买或可替换"})
    seasonings_out = []
    for s in rec["seasonings"]:
        have = is_pantry(s["name"]) or s["name"] in have_names or _norm(s["name"]) in have_norm
        note = "常备" if have else ("可选，没有可不加" if s.get("optional") else "缺少，建议购买或用替代品")
        seasonings_out.append({"name": s["name"], "amount": s["amount"], "unit": s["unit"],
                               "optional": bool(s.get("optional")), "is_existing": have, "note": note})
    out = {
        "id": rec["id"], "title": rec["title"], "description": rec.get("description", ""),
        "cuisine": rec.get("cuisine", "家常菜"),
        "prep_time_minutes": rec.get("prep_time_minutes", 5),
        "cook_time_minutes": rec.get("cook_time_minutes", 10),
        "difficulty": rec.get("difficulty", "简单"),
        "calories_kcal": rec.get("calories_kcal", 0),
        "servings": rec.get("servings", 2),
        "appliances_needed": rec.get("appliances_needed", []),
        "ingredients_used": ingredients_used,
        "seasonings": seasonings_out,
        "steps": rec["steps"],
        "nutrition_highlights": rec.get("nutrition_highlights", {}),
    }
    try:
        from app.recommend.optimize import diet_score
        d = diet_score(rec)
        out["_diet"] = {"score": d["score"], "level": d["level"]}
    except Exception:  # noqa: BLE001 — 膳食分是附加信息，失败不影响主流程
        pass
    return out


def specify(dish: str, user_id: int | None = None, use_fridge: bool = True) -> dict:
    """指定点菜（查缺补漏）：用户点菜 → 找菜谱 → 对照冰箱/输入算差额

    返回：{status, matched_recipes: [完整菜谱 + ingredients_used 标注 is_existing], missing: 缺失汇总}
    """
    from app.recommend.recipes import find_by_title
    from app.kitchen.fridge import get_fridge

    dish = (dish or "").strip()
    if not dish:
        raise ValueError("请告诉我想吃什么菜")
    candidates = find_by_title(dish)
    if not candidates:
        return {"status": "not_found", "message": f"菜谱库暂时没有「{dish}」，试试其他菜名或相近做法", "matched_recipes": [], "missing": []}

    # 可用库存 = 冰箱 + 用户输入（specify 无输入，只用冰箱；也可以让前端传已有食材）
    have: list[dict] = []
    if user_id is not None and use_fridge:
        have = get_fridge(user_id)
    have_names = {h["name"] for h in have}

    results = []
    all_missing = {}
    for rec in candidates[:3]:
        out = annotate_recipe(rec, have_names)
        for item in out["ingredients_used"]:
            if not item["is_existing"]:
                all_missing.setdefault(item["name"], item)
        results.append(out)
    return {
        "status": "success",
        "query": dish,
        "matched_recipes": results,
        "missing": [{"name": k, "amount": v.get("amount", ""), "unit": v.get("unit", "")} for k, v in all_missing.items()],
    }


if __name__ == "__main__":
    demo_text = "我冰箱里只有：2个西红柿、3个鸡蛋、半块豆腐、还有一点猪肉末。调料有盐、生抽、食用油、蒜。厨房设备只有平底锅和电饭煲，想在20分钟内搞定晚餐，不要太辣。"
    result = recommend(demo_text)
    print(json.dumps(result, ensure_ascii=False, indent=1)[:1500])
