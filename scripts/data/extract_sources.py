"""提取文本型 PDF + docx 配方 → 中间文本（供 LLM 结构化）

输出：data/source_extracted/ 下每个源一个 .txt
"""
import os
import pathlib
import sys

from pypdf import PdfReader
from docx import Document

SRC = pathlib.Path(os.getenv("RECIPE_SOURCE_DIR", "data/source_raw"))   # 原書檔案，不隨倉庫分發
OUT = pathlib.Path(__file__).resolve().parents[2] / "data" / "source_extracted"
OUT.mkdir(parents=True, exist_ok=True)

TEXT_PDFS = [
    "三十六种凉菜调味汁配方.pdf",
    "特色小吃秘籍 -【无水印】.pdf",
    "酒店招牌凉菜100款 .pdf",
]


def extract_pdf(path: pathlib.Path) -> str:
    reader = PdfReader(str(path))
    pages = []
    for i, page in enumerate(reader.pages):
        t = (page.extract_text() or "").strip()
        if t:
            pages.append(f"<!-- 第{i + 1}页 -->\n{t}")
    return "\n\n".join(pages)


def extract_docx(path: pathlib.Path) -> str:
    doc = Document(str(path))
    return "\n".join(p.text.strip() for p in doc.paragraphs if p.text.strip())


# 1. 文本型 PDF
for name in TEXT_PDFS:
    p = SRC / name
    if not p.exists():
        print(f"跳过(不存在): {name}")
        continue
    text = extract_pdf(p)
    out_name = pathlib.Path(name).stem + ".txt"
    (OUT / out_name).write_text(text, encoding="utf-8")
    print(f"✅ PDF {name}: {len(text)} 字符 → {out_name}")

# 2. docx 香肠配方
docx_dir = SRC / "50香肠配方"
n = 0
for p in sorted(docx_dir.glob("*.docx")):
    text = extract_docx(p)
    (OUT / f"香肠_{p.stem}.txt").write_text(text, encoding="utf-8")
    n += 1
print(f"✅ docx 香肠配方: {n} 个 → 香肠_*.txt")

print("\n完成。中间文件在:", OUT)
