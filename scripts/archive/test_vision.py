"""测试智谱 GLM-4V 视觉识别（用程序生成的测试图）"""
import base64
import io
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(".").resolve() / ".env")


def make_test_image():
    """生成一张简单测试图：红圆（西红柿）+ 白圆（鸡蛋）"""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (400, 300), "white")
    d = ImageDraw.Draw(img)
    d.ellipse([60, 80, 180, 200], fill=(220, 40, 40))     # 西红柿
    d.ellipse([230, 60, 310, 140], fill=(245, 240, 220))   # 鸡蛋1
    d.ellipse([250, 150, 330, 230], fill=(245, 240, 220))  # 鸡蛋2
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def call_vision(image_b64: str) -> dict:
    import urllib.request
    body = {
        "model": os.getenv("VISION_MODEL", "glm-4v-flash"),
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
                {"type": "text", "text": "识别图中的食材，返回JSON: {\"detected_ingredients\":[{\"name\":\"\",\"amount\":0,\"unit\":\"\"}]} 不要其他文字"},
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
        return json.loads(resp.read().decode("utf-8"))


if __name__ == "__main__":
    img = make_test_image()
    print("测试图已生成，调用 GLM-4V...")
    r = call_vision(img)
    content = r["choices"][0]["message"]["content"]
    print("识别结果:", content[:300])
