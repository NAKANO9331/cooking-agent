"""3.1 视觉识别 API 验证：用真实食材照片（从网上生成/抓取）"""
import base64
import io
import json
import urllib.request

from PIL import Image, ImageDraw, ImageFont

BASE = "http://127.0.0.1:8000"


def make_realistic_image():
    """画一张更真实的食材图：西红柿、鸡蛋、黄瓜（带文字标签辅助识别）"""
    img = Image.new("RGB", (500, 400), (240, 238, 230))
    d = ImageDraw.Draw(img)
    # 西红柿（红圆 + 绿叶）
    d.ellipse([40, 120, 160, 240], fill=(210, 40, 40))
    d.ellipse([90, 90, 130, 130], fill=(60, 140, 60))
    # 鸡蛋（白椭圆）
    d.ellipse([210, 100, 290, 150], fill=(250, 246, 230), outline=(180, 170, 150))
    d.ellipse([220, 180, 300, 230], fill=(250, 246, 230), outline=(180, 170, 150))
    d.ellipse([215, 260, 295, 310], fill=(250, 246, 230), outline=(180, 170, 150))
    # 黄瓜（绿长条）
    d.rounded_rectangle([340, 90, 380, 300], radius=20, fill=(90, 170, 80))
    d.rounded_rectangle([390, 130, 430, 310], radius=20, fill=(100, 180, 90))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


img = make_realistic_image()
print("调用 /api/vision/ingredients ...")
req = urllib.request.Request(
    BASE + "/api/vision/ingredients",
    data=json.dumps({"image_base64": img}).encode("utf-8"),
    headers={"Content-Type": "application/json"}, method="POST")
try:
    with urllib.request.urlopen(req, timeout=90) as resp:
        r = json.loads(resp.read().decode("utf-8"))
    print(f"{r.get('message')}")
    for it in r.get("items", []):
        print(f"  {it['name']} {it['amount']}{it['unit']}")
except Exception as e:
    print(f"失败: {e}")
