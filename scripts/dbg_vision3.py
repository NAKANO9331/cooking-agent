"""遍历 jpg 找菜品图测试识别"""
import base64
import glob
import json
import os
import urllib.request
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(Path(".").resolve() / ".env")

cands = glob.glob(r"C:\Users\zzy\Desktop\一看就会四季家常菜一本全\江湖特色爆款88道\*.jpg")
print(f"共 {len(cands)} 张，试 6 张:")
for p in cands[1:7]:
    b64 = base64.b64encode(Path(p).read_bytes()).decode()
    body = {
        "model": os.getenv("VISION_MODEL", "glm-4v-flash"),
        "messages": [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
            {"type": "text", "text": "这张图是什么？如果是菜品/食材，列出主要食材中文名。简短回答。"},
        ]}],
    }
    req = urllib.request.Request(
        os.getenv("VISION_BASE_URL") + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {os.getenv('VISION_API_KEY', '')}"},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            r = json.loads(resp.read().decode("utf-8"))
        print(f"  {Path(p).name[:30]}: {r['choices'][0]['message']['content'][:80]}")
    except Exception as e:
        print(f"  {Path(p).name[:30]}: 错误 {e}")
