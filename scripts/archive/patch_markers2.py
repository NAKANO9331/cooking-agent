"""收紧 RECIPE_MARKERS：原料/辅料带冒号 + 步骤编号 双条件"""
import re
import sys
from pathlib import Path

p = "scripts/structurize.py"
t = open(p, encoding="utf-8").read()

old = '''RECIPE_MARKERS = ("制作", "做法", "步骤")  # 强菜谱标志：排除食材百科/文化介绍页


def split_blocks(text: str) -> list[str]:
    """按页标记切分；只保留含菜谱标记（原料/主料/辅料/制作/做法）的块

    OCR 扫描书多列排版，知识介绍与菜谱混在同一页——过滤无菜谱标记的块，
    减少 LLM 空转并提高菜谱识别率。
    """
    pages = re.split(r"<!-- 第\\d+页 -->", text)
    kept = []
    for p in pages:
        p = p.strip()
        if len(p) > 20 and any(m in p for m in RECIPE_MARKERS):
            kept.append(p)
    return kept'''

new = '''RECIPE_MARKERS = ("原料", "主料", "辅料", "配料", "调料")
STEP_RE = re.compile(r"[1１]\\s*[、.]|第[一二三四五]步|步骤[一二三四五]")


def _looks_like_recipe_page(p: str) -> bool:
    """菜谱页判定：含 原料/主料/辅料 标记 且 含步骤编号（1、/1.）"""
    has_ing = any(m in p for m in RECIPE_MARKERS)
    has_step = bool(STEP_RE.search(p))
    return has_ing and has_step


def split_blocks(text: str) -> list[str]:
    """按页标记切分；只保留菜谱页（原料标记 + 步骤编号双条件）

    OCR 扫描书多列排版，食材百科/文化介绍页也常含"原料/制作"字样，
    必须叠加步骤编号条件过滤，避免 LLM 空转。
    """
    pages = re.split(r"<!-- 第\\d+页 -->", text)
    kept = []
    for pg in pages:
        pg = pg.strip()
        if len(pg) > 20 and _looks_like_recipe_page(pg):
            kept.append(pg)
    return kept'''

if old in t:
    t = t.replace(old, new)
    open(p, "w", encoding="utf-8", newline="\n").write(t)
    print("split_blocks 已改为双条件判定")
else:
    print("未找到原文，检查格式")

# 验证各书过滤效果
sys.path.insert(0, ".")
for book in ["ocr_DM经典川菜100款.txt", "ocr_DM经典淮扬菜100款.txt", "ocr_DM中国百面.txt",
             "ocr_中国四大烧烤.txt", "ocr_DM经典粤菜100款.txt", "ocr_DM经典鲁菜100款.txt",
             "ocr_DM经典湘菜100款.txt"]:
    tt = Path("data/source_extracted", book).read_text(encoding="utf-8")
    pages = re.split(r"<!-- 第\d+页 -->", tt)
    n = sum(1 for pg in pages if len(pg) > 20 and _looks_like_recipe_page(pg))
    print(f"{book}: 菜谱页 {n}/{len(pages)}")
