"""直接调智谱 API 看原始响应"""
import base64
import json
import os
import urllib.request
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(Path(".").resolve() / ".env")

p = r"C:\Users\zzy\Desktop\一看就会四季家常菜一本全\江湖特色爆款88道\mmexport1504337366266.jpg"
b64 = base64.b64encode(Path(p).read_bytes()).decode()
print(f"图片 base64 长度: {len(b64)}")

body = {
    "model": os.getenv("VISION_MODEL", "glm-4v-flash"),
    "messages": [{
        "role": "user",
        "content": [
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
            {"type": "text", "text": "识别图中的食材，返回JSON {\"detected_ingredients\":[{\"name\":\"\",\"amount\":0,\"unit\":\"\"}]}"},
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
try:
    with urllib.request.urlopen(req, timeout=90) as resp:
        r = json.loads(resp.read().decode("utf-8"))
    print("=== 原始响应 ===")
    print(json.dumps(r, ensure_ascii=False)[:800])
except Exception as e:
    print(f"API 错误: {e}")
    if hasattr(e, "read"):
        print(e.read().decode("utf-8", errors="ignore")[:500])
