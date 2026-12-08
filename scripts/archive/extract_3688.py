"""提取 3688道家常菜谱.pdf 全文 → 中间文本（有文本层，直接提取）"""
import pathlib
import pymupdf

SRC = pathlib.Path(r"C:\Users\zzy\Desktop\一看就会四季家常菜一本全\3688道家常菜谱.pdf")
OUT = pathlib.Path(r"C:\Users\zzy\Desktop\agent\cooking-agent\data\source_extracted\3688道家常菜谱.txt")

doc = pymupdf.open(str(SRC))
lines = []
for i, page in enumerate(doc):
    t = page.get_text().strip()
    if t:
        lines.append(f"<!-- 第{i + 1}页 -->\n{t}")
OUT.write_text("\n\n".join(lines), encoding="utf-8")
print(f"提取完成: {OUT} ({OUT.stat().st_size / 1024:.0f} KB, {len(lines)} 页)")

# 快速统计：估算菜谱数量（数"菜名行"模式）
import re
text = OUT.read_text(encoding="utf-8")
# 正文菜谱通常以数字编号 + 菜名开头（如 "1 五花肉切片" 是步骤，菜名行更靠标题）
print("总字符:", len(text))
