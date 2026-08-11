"""验证各书菜谱页过滤效果"""
import re
import sys
from pathlib import Path

sys.path.insert(0, ".")
from scripts.structurize import split_blocks

for book in ["ocr_DM经典川菜100款.txt", "ocr_DM经典淮扬菜100款.txt", "ocr_DM中国百面.txt",
             "ocr_中国四大烧烤.txt", "ocr_DM经典粤菜100款.txt", "ocr_DM经典鲁菜100款.txt",
             "ocr_DM经典湘菜100款.txt", "ocr_熟食卤菜宝典1.txt", "ocr_熟食卤菜宝典2.txt",
             "ocr_精品浇头臊子卤技术配方全套.txt", "ocr_包子馅饺子馅等配方.txt",
             "ocr_君之书《跟着君之学烘焙》.txt", "ocr_江湖特色爆款88道.txt"]:
    tt = Path("data/source_extracted", book).read_text(encoding="utf-8")
    pages = re.split(r"<!-- 第\d+页 -->", tt)
    n = len(split_blocks(tt))
    print(f"{book}: 菜谱页 {n}/{len(pages)}")
