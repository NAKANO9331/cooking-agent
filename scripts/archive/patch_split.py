"""改造 split_blocks：只保留含菜谱标记的块"""
import re

p = "scripts/structurize.py"
t = open(p, encoding="utf-8").read()

old = '''def split_blocks(text: str) -> list[str]:
    """按页标记切分后，再按菜名标题行聚合（简单策略：按页分块）"""
    pages = re.split(r"<!-- 第\\d+页 -->", text)
    return [p.strip() for p in pages if len(p.strip()) > 20]'''

new = '''RECIPE_MARKERS = ("原料", "主料", "辅料", "配料", "制作", "做法", "步骤")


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

if old in t:
    t = t.replace(old, new)
    open(p, "w", encoding="utf-8", newline="\n").write(t)
    print("split_blocks 已改造：只保留含菜谱标记的块")
else:
    print("未找到原文")
