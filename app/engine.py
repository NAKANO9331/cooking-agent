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

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from app.prompts import INPUT_PARSE_PROMPT, assemble_output, build_summary
from app.recipes import match_recipes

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
    """LLM 解析用户输入 → 结构化 JSON；失败时回退空结构"""
    resp = get_llm().invoke([
        ("system", INPUT_PARSE_PROMPT),
        ("human", f"【用户输入】\n{text}"),
    ])
    content = resp.content if hasattr(resp, "content") else str(resp)
    parsed = _extract_json(content)
    if not parsed:
        parsed = {}
    # 清洗：确保字段类型正确
    return {
        "available": [{"name": str(i.get("name", "")).strip(), "amount": str(i.get("amount", "")).strip(),
                       "unit": str(i.get("unit", "")).strip()}
                      for i in parsed.get("available", []) if str(i.get("name", "")).strip()],
        "seasonings": [str(s).strip() for s in parsed.get("seasonings", []) if str(s).strip()],
        "appliances": [str(a).strip() for a in parsed.get("appliances", []) if str(a).strip()],
        "time_limit_minutes": parsed.get("time_limit_minutes"),
        "restrictions": [str(r).strip() for r in parsed.get("restrictions", []) if str(r).strip()],
    }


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


def recommend(text: str, top_n: int = 3) -> dict:
    """消库存推荐主入口。text: 用户自由文本。返回 2.txt Schema 输出。"""
    if not text or not text.strip():
        raise ValueError("输入不能为空")

    parsed = _parse_input(text)
    available = parsed["available"]
    if not available:
        raise ValueError("没有解析到食材，请描述一下冰箱里有什么（如：2个西红柿、3个鸡蛋）")

    matched = match_recipes(
        available=available,
        seasonings=parsed["seasonings"],
        appliances=parsed["appliances"],
        time_limit_minutes=parsed["time_limit_minutes"],
        restrictions=parsed["restrictions"],
        top_n=top_n,
    )
    # 把已有调料传给组装器（用于 is_existing 标注）
    for m in matched:
        m["_have_seasonings"] = parsed["seasonings"]

    summary = build_summary(matched, parsed["time_limit_minutes"])
    output = assemble_output(matched, summary)
    output["_meta"] = {
        "parsed_input": parsed,
        "matched_count": len(matched),
    }
    return output


if __name__ == "__main__":
    demo_text = "我冰箱里只有：2个西红柿、3个鸡蛋、半块豆腐、还有一点猪肉末。调料有盐、生抽、食用油、蒜。厨房设备只有平底锅和电饭煲，想在20分钟内搞定晚餐，不要太辣。"
    result = recommend(demo_text)
    print(json.dumps(result, ensure_ascii=False, indent=1)[:1500])
