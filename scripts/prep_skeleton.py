"""OCR 菜谱骨架提取：规则过滤交错文本，重组为紧凑菜谱文本

思路：OCR 扫描书多列排版导致知识文字与菜谱交错，LLM 无法拼接。
本脚本按"原料/辅料/调料/制作/步骤编号"等强标记提取菜谱骨架行，
丢弃百科/介绍行，输出紧凑文本 → LLM 精修（识别率大幅提升）。

用法: python scripts/prep_skeleton.py
产出: data/source_extracted/skel_*.txt（保留页标记）
"""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "data" / "source_extracted"
OUT = SRC

# 行级强标记：菜谱骨架行
KEEP_KEYWORDS = ("原料", "辅料", "主料", "配料", "调料", "制作", "做法", "步骤")
STEP_RE = re.compile(r"^[1-9１-９一二三四五六七八九十][、.．]")
AMOUNT_RE = re.compile(r"[\d.]+(克|g|G|毫升|ml|ML|个|只|根|片|段|块|勺|匙|斤|两|钱|粒|条|瓣|把)")


def extract_skeleton(page_text: str) -> str:
    """从一页 OCR 文本提取菜谱骨架"""
    lines = page_text.splitlines()
    kept = []
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if any(k in line for k in KEEP_KEYWORDS):
            kept.append(line)
        elif STEP_RE.match(line):
            kept.append(line)
        elif AMOUNT_RE.search(line) and len(line) < 40:
            # 短食材行（"鸡胗片150克，"），过滤长介绍行
            kept.append(line)
    # 去重保序
    seen = set()
    out = []
    for l in kept:
        if l not in seen:
            seen.add(l)
            out.append(l)
    return "\n".join(out)


def process(book: str) -> int:
    t = (SRC / book).read_text(encoding="utf-8")
    pages = re.split(r"(<!-- 第\d+页 -->)", t)
    out_parts = []
    n_kept = 0
    # split 带捕获组：开头可能空串，从第一个 marker 开始，步进 2
    for i in range(1, len(pages) - 1, 2):
        marker = pages[i]
        body = pages[i + 1]
        if marker.startswith("<!--"):
            skel = extract_skeleton(body)
            if len(skel) > 30:
                out_parts.append(marker)
                out_parts.append(skel)
                n_kept += 1
    out_name = OUT / ("skel_" + book)
    out_name.write_text("".join(out_parts), encoding="utf-8")
    return n_kept


if __name__ == "__main__":
    books = ["ocr_DM经典川菜100款.txt", "ocr_DM经典淮扬菜100款.txt", "ocr_DM经典粤菜100款.txt",
             "ocr_DM经典鲁菜100款.txt", "ocr_DM经典湘菜100款.txt", "ocr_DM中国百面.txt",
             "ocr_君之书《跟着君之学烘焙》.txt", "ocr_熟食卤菜宝典1.txt", "ocr_熟食卤菜宝典2.txt",
             "ocr_中国四大烧烤.txt", "ocr_包子馅饺子馅等配方.txt", "ocr_精品浇头臊子卤技术配方全套.txt"]
    for b in books:
        n = process(b)
        size = (OUT / ("skel_" + b)).stat().st_size
        print(f"{b}: 骨架页 {n} 页, {size//1024}KB")
