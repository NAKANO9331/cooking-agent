"""用真实菜品照片测试视觉识别"""
import base64
import glob
import json
import sys
import urllib.request
from pathlib import Path

cands = (glob.glob(r"C:\Users\zzy\Desktop\一看就会四季家常菜一本全\**\*.jpg", recursive=True)
         or glob.glob(r"C:\Users\zzy\Desktop\一看就会四季家常菜一本全\*.jpg"))
print(f"找到 {len(cands)} 张 jpg")
if not cands:
    sys.exit(0)
p = cands[0]
print(f"用: {p} ({Path(p).stat().st_size // 1024}KB)")
b64 = base64.b64encode(Path(p).read_bytes()).decode()
req = urllib.request.Request(
    "http://127.0.0.1:8000/api/vision/ingredients",
    data=json.dumps({"image_base64": b64}).encode("utf-8"),
    headers={"Content-Type": "application/json"}, method="POST")
with urllib.request.urlopen(req, timeout=90) as resp:
    r = json.loads(resp.read().decode("utf-8"))
print(r.get("message"))
for it in r.get("items", []):
    print(f"  {it['name']} {it['amount']}{it['unit']}")
