"""测试 GLM-4V 是否真的能看图：描述图片内容"""
import base64
import json
import os
import urllib.request
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(Path(".").resolve() / ".env")

p = r"C:\Users\zzy\Desktop\一看就会四季家常菜一本全\江湖特色爆款88道\mmexport1504337366266.jpg"
b64 = base64.b64encode(Path(p).read_bytes()).decode()

for prompt in ["用中文描述这张图片里有什么（100字内）", "这张图里是菜吗？是什么菜？"]:
    body = {
        "model": os.getenv("VISION_MODEL", "glm-4v-flash"),
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                {"type": "text", "text": prompt},
            ],
        }],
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
        print(f"Q: {prompt}")
        print(f"A: {r['choices'][0]['message']['content'][:200]}")
        print()
    except Exception as e:
        print(f"Q: {prompt} → 错误: {e}")
