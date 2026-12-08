"""勘察《一看就会四季家常菜一本全》各类数据的可提取质量"""
import sys
sys.path.insert(0, r"C:\Users\zzy\.openclaw\workspace\fastapi-blog")

SRC = r"C:\Users\zzy\Desktop\一看就会四季家常菜一本全"

print("=== 1. PDF 文本层检测（pypdf）===")
from pypdf import PdfReader
import pathlib
pdf = pathlib.Path(SRC) / "三十六种凉菜调味汁配方.pdf"
reader = PdfReader(str(pdf))
print(f"页数: {len(reader.pages)}")
# 抽 2 页看有没有文本层
for i in [0, 1]:
    t = (reader.pages[i].extract_text() or "").strip()
    print(f"  第{i+1}页文本({len(t)}字符): {t[:120]!r}")

print("\n=== 2. docx 香肠配方 ===")
from docx import Document
doc = Document(str(pathlib.Path(SRC) / "50香肠配方" / "哈尔滨红肠原料配方.docx"))
texts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
print(f"段落数: {len(texts)}")
for t in texts[:8]:
    print("  ", t[:60])

print("\n=== 3. 江湖爆款 jpg 数量 ===")
imgs = list(pathlib.Path(SRC).glob("江湖特色爆款88道/*.jpg"))
print(f"jpg 数量: {len(imgs)}")

print("\n=== 4. PDF 是否扫描版（看大 PDF）===")
pdf2 = pathlib.Path(SRC) / "DM经典川菜100款.pdf"
r2 = PdfReader(str(pdf2))
print(f"川菜100款 页数: {len(r2.pages)}")
t2 = (r2.pages[5].extract_text() or "").strip()
print(f"  第6页文本({len(t2)}字符): {t2[:100]!r}")
