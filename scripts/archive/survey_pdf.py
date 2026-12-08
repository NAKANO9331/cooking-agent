"""扫描所有 PDF 的文本层质量"""
import pathlib
from pypdf import PdfReader

SRC = pathlib.Path(r"C:\Users\zzy\Desktop\一看就会四季家常菜一本全")

for pdf in sorted(SRC.glob("*.pdf")):
    try:
        reader = PdfReader(str(pdf))
        n_pages = len(reader.pages)
        # 抽 3 页（前/中/后）统计文本量
        total = 0
        samples = []
        for i in [0, n_pages // 2, n_pages - 1]:
            t = (reader.pages[i].extract_text() or "").strip()
            total += len(t)
            samples.append(len(t))
        status = "✅ 文本层" if total > 300 else "❌ 扫描版"
        print(f"{status} {pdf.name[:30]:32s} {n_pages:4d}页 文本量{samples}")
    except Exception as e:
        print(f"⚠️  {pdf.name[:30]:32s} 错误: {str(e)[:50]}")
