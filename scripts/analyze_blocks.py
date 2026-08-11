"""分析：各书含"制作/做法"的块数 vs 含"原料"的块数"""
import re
from pathlib import Path

for book in ["ocr_DM经典川菜100款.txt", "ocr_DM经典淮扬菜100款.txt", "ocr_DM中国百面.txt"]:
    t = Path("data/source_extracted", book).read_text(encoding="utf-8")
    pages = re.split(r"<!-- 第\d+页 -->", t)
    n_zuozhi = sum(1 for p in pages if "制作" in p and len(p) > 20)
    n_zuofa = sum(1 for p in pages if "做法" in p and len(p) > 20)
    n_yuanliao = sum(1 for p in pages if "原料" in p and len(p) > 20)
    n_steps = sum(1 for p in pages if re.search(r"[1２]、|\n\d+[\.、]", p) and len(p) > 20)
    print(f"{book}: 制作:{n_zuozhi} 做法:{n_zuofa} 原料:{n_yuanliao} 步骤编号:{n_steps} 总页:{len(pages)}")
