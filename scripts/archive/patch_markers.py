"""RECIPE_MARKERS 收紧：只保留强菜谱标志（制作/做法/步骤），排除食材百科页"""
p = "scripts/structurize.py"
t = open(p, encoding="utf-8").read()

old = 'RECIPE_MARKERS = ("原料", "主料", "辅料", "配料", "制作", "做法", "步骤")'
new = 'RECIPE_MARKERS = ("制作", "做法", "步骤")  # 强菜谱标志：排除食材百科/文化介绍页'

if old in t:
    t = t.replace(old, new)
    open(p, "w", encoding="utf-8", newline="\n").write(t)
    print("markers 已收紧")
else:
    print("未找到")

# 验证过滤效果
import re
from pathlib import Path
sys_p = __import__("sys")
sys_p.path.insert(0, ".")
for book in ["ocr_DM经典川菜100款.txt", "ocr_DM经典淮扬菜100款.txt", "ocr_DM中国百面.txt",
             "ocr_中国四大烧烤.txt", "ocr_江湖特色爆款88道.txt"]:
    tt = Path("data/source_extracted", book).read_text(encoding="utf-8")
    pages = re.split(r"<!-- 第\d+页 -->", tt)
    n = sum(1 for pp in pages if len(pp) > 20 and any(m in pp for m in ("制作", "做法", "步骤")))
    print(f"{book}: {n}/{len(pages)} 页")
