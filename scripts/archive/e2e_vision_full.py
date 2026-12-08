"""完整管道验证：真实食材图 → /api/vision/ingredients"""
import base64
import json
import urllib.request
from pathlib import Path

p = r"C:\Users\zzy\Desktop\一看就会四季家常菜一本全\江湖特色爆款88道\mmexport1504338112498.jpg"
b64 = base64.b64encode(Path(p).read_bytes()).decode()
print(f"图片: {Path(p).name}")

req = urllib.request.Request(
    "http://127.0.0.1:8000/api/vision/ingredients",
    data=json.dumps({"image_base64": b64}).encode("utf-8"),
    headers={"Content-Type": "application/json"}, method="POST")
with urllib.request.urlopen(req, timeout=90) as resp:
    r = json.loads(resp.read().decode("utf-8"))
print(r.get("message"))
for it in r.get("items", []):
    print(f"  {it['name']} {it['amount']}{it['unit']}")
