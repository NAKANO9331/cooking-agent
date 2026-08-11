"""本地直接测 vision.parse_fridge_image"""
import base64
import sys
from pathlib import Path

sys.path.insert(0, ".")
from app import vision

p = r"C:\Users\zzy\Desktop\一看就会四季家常菜一本全\江湖特色爆款88道\mmexport1504338112498.jpg"
b64 = base64.b64encode(Path(p).read_bytes()).decode()

print("1. 直接调 _call_vision:")
content = vision._call_vision(b64)
print(f"   原始返回: {content[:300]}")

print("\n2. _extract_json:")
parsed = vision._extract_json(content)
print(f"   parsed: {parsed}")

print("\n3. parse_fridge_image:")
items = vision.parse_fridge_image(b64)
print(f"   items: {items}")
