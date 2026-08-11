"""视觉识别管道：拍照/上传图片 → 识别食材 → sanitize 清洗 → 结构化列表

对应 third/plan.txt 3.1：调用视觉大模型（智谱 GLM-4V）识别冰箱/食材照片
"""
import base64
import json
import os
import re
import urllib.request
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from app.sanitize import sanitize_ingredient

VISION_PROMPT = """识别图片中能看到的所有食材和调料（蔬菜/水果/肉类/海鲜/蛋奶/调味品/干货都算，成品菜可以推测其主要食材）。
对每种食材输出：
1. name：中文名称（如"西红柿"、"鸡蛋"、"土豆"、"生抽"），尽量精确
2. amount：估算数量（整数或小数）
3. unit：单位（个/根/把/克/袋/盒/瓶等；不确定用"份"）
4. 图片里看不出是什么的，name 用"未知食材"，amount 1，unit "份"
只输出 JSON，不要任何解释文字：
{"detected_ingredients":[{"name":"西红柿","amount":2,"unit":"个"}]}"""


def _call_vision(image_b64: str, prompt: str = VISION_PROMPT) -> str:
    """调用智谱 GLM-4V（OpenAI 兼容）"""
    body = {
        "model": os.getenv("VISION_MODEL", "glm-4v-flash"),
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
                {"type": "text", "text": prompt},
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


def parse_fridge_image(image_b64: str) -> list[dict]:
    """图片 → 清洗后的食材列表"""
    content = _call_vision(image_b64)
    parsed = _extract_json(content) or {}
    raw_items = parsed.get("detected_ingredients", [])
    out = []
    for item in raw_items:
        name, amount, unit = sanitize_ingredient(
            item.get("name", ""), item.get("amount", 1), item.get("unit", ""))
        if name == "未知食材" and not str(item.get("name", "")).strip():
            continue
        out.append({"name": name, "amount": amount, "unit": unit})
    return out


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
        print("用法: python -m app.vision <图片路径>")
