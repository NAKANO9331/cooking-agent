"""本地完整测试 parse_fridge_image（真实图）"""
import base64
import sys
import traceback
from pathlib import Path

sys.path.insert(0, ".")
from app.vision import parse_fridge_image

p = r"C:\Users\zzy\Desktop\一看就会四季家常菜一本全\江湖特色爆款88道\mmexport1504338112498.jpg"
b64 = base64.b64encode(Path(p).read_bytes()).decode()
try:
    items = parse_fridge_image(b64)
    print(f"识别 {len(items)} 种:")
    for it in items[:10]:
        print(f"  {it['name']} {it['amount']}{it['unit']}")
except Exception:
    traceback.print_exc()
