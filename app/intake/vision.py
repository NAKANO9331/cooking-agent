"""视觉识别管道：拍照/上传图片 → 识别食材（名称/数量/保存天数）→ sanitize 清洗 → 结构化列表

对应 third/plan.txt 3.1：调用视觉大模型（智谱 GLM-4.6V）识别冰箱/食材照片
保存天数（shelf_days）由模型预估（包装上有期限就照期限算），没给或不合理时退回 shelf_life.json 的食材类型保鲜期；
前端清单上都能改，确认后才写进冰箱
"""
import base64
import json
import os
import re
import urllib.request
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

from app.intake.sanitize import sanitize_ingredient

MAX_SHELF_DAYS = 3650

VISION_PROMPT = """识别图片中能看到的所有食材和调料（蔬菜/水果/肉类/海鲜/蛋奶/调味品/干货都算，成品菜可以推测其主要食材）。
对每种食材输出：
1. name：中文名称（如"西红柿"、"鸡蛋"、"土豆"、"生抽"），尽量精确
2. amount：估算数量（整数或小数）
3. unit：单位（个/根/把/克/袋/盒/瓶等；不确定用"份"）
4. shelf_days：放冰箱（冷冻食品就照冷冻）大约还能保存几天，整数。包装上看得到有效期限/保存期限时，照期限算到今天（{today}）还剩几天；看不到就依食材种类和新鲜程度估计
5. 图片里看不出是什么的，name 用"未知食材"，amount 1，unit "份"，shelf_days 3
只输出 JSON，不要任何解释文字：
{{"detected_ingredients":[{{"name":"西红柿","amount":2,"unit":"个","shelf_days":5}}]}}"""


def build_prompt() -> str:
    """辨识提示词：带上今天日期（台湾时区），模型才能把包装上的期限换算成剩几天"""
    from datetime import datetime

    from app.core.envtools import TZ
    return VISION_PROMPT.format(today=datetime.now(TZ).strftime("%Y-%m-%d"))


def _call_vision(image_b64: str, prompt: str | None = None) -> str:
    """调用智谱视觉模型（OpenAI 兼容，默认 GLM-4.6V）

    GLM-4.6V 默认会先「思考」（慢 4–8 倍、辨识的食材反而较少），辨识食材用不到，默认关闭；
    旧模型（glm-4v-flash）收到 thinking 参数会忽略
    """
    body = {
        "model": os.getenv("VISION_MODEL", "glm-4.6v"),
        "thinking": {"type": os.getenv("VISION_THINKING", "disabled")},
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
                {"type": "text", "text": prompt or build_prompt()},
            ],
        }],
        "temperature": 0.1,
    }
    req = urllib.request.Request(
        os.getenv("VISION_BASE_URL", "https://open.bigmodel.cn/api/paas/v4") + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {os.getenv('VISION_API_KEY', '')}"},
        method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        r = json.loads(resp.read().decode("utf-8"))
    return r["choices"][0]["message"]["content"]


def _extract_json(text: str) -> dict | None:
    """容忍多种输出格式：```json 包裹 / 数组 / 对象"""
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|```\s*$", "", text, flags=re.S).strip()
    # 1. 整体就是 JSON（数组 → 包成 detected_ingredients）
    try:
        obj = json.loads(text)
        if isinstance(obj, list):
            return {"detected_ingredients": obj}
        return obj
    except json.JSONDecodeError:
        pass
    # 2. 数组 → 包成 detected_ingredients
    m = re.search(r"\[.*\]", text, re.S)
    if m:
        try:
            arr = json.loads(m.group(0))
            return {"detected_ingredients": arr} if isinstance(arr, list) else None
        except json.JSONDecodeError:
            pass
    # 3. 对象
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            pass
    return None


def _to_shelf_days(v) -> int | None:
    try:
        days = int(round(float(v)))
    except (TypeError, ValueError):
        return None
    return days if 0 <= days <= MAX_SHELF_DAYS else None


def merge_items(items: list[dict]) -> list[dict]:
    """同名（且同单位）的食材合并成一条、数量相加，保持第一次出现的顺序（例：两根香蕉 → 香蕉 ×2）
    保存天数取较短的那个（宁可早点提醒）"""
    merged: dict[tuple, dict] = {}
    for it in items:
        key = (it["name"], it.get("unit", ""))
        if key in merged:
            try:
                total = float(merged[key]["amount"]) + float(it.get("amount", 1))
                merged[key]["amount"] = int(total) if total.is_integer() else round(total, 2)
            except (TypeError, ValueError):
                pass
            days = [d for d in (merged[key].get("shelf_days"), it.get("shelf_days")) if d is not None]
            if days:
                merged[key]["shelf_days"] = min(days)
        else:
            merged[key] = dict(it)
    return list(merged.values())


def parse_fridge_image(image_b64: str) -> list[dict]:
    """图片 → 清洗后的食材列表 [{name, amount, unit, shelf_days}]"""
    from app.kitchen.fridge import default_shelf_days
    content = _call_vision(image_b64, build_prompt())
    parsed = _extract_json(content) or {}
    raw_items = parsed.get("detected_ingredients", [])
    out = []
    for item in raw_items:
        name, amount, unit = sanitize_ingredient(
            item.get("name", ""), item.get("amount", 1), item.get("unit", ""))
        if name == "未知食材" and not str(item.get("name", "")).strip():
            continue
        days = _to_shelf_days(item.get("shelf_days"))
        out.append({"name": name, "amount": amount, "unit": unit,
                    "shelf_days": days if days is not None else default_shelf_days(name)})
    return merge_items(out)


def parse_image_file(image_path: str | Path) -> list[dict]:
    """本地图片文件 → 食材列表"""
    p = Path(image_path)
    b64 = base64.b64encode(p.read_bytes()).decode()
    return parse_fridge_image(b64)


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        items = parse_image_file(sys.argv[1])
        print(json.dumps(items, ensure_ascii=False, indent=1))
    else:
        print("用法: python -m app.intake.vision <图片路径>")
