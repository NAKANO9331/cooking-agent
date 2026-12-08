"""勘察 3688道家常菜谱.pdf"""
import pathlib
import pymupdf

SRC = pathlib.Path(r"C:\Users\zzy\Desktop\一看就会四季家常菜一本全\3688道家常菜谱.pdf")

doc = pymupdf.open(str(SRC))
print(f"页数: {len(doc)}")
print(f"文件大小: {SRC.stat().st_size / 1048576:.0f} MB")

# 文本层检测：抽 3 页
for i in [0, 5, len(doc) // 2, len(doc) - 1]:
    t = doc[i].get_text().strip()
    print(f"  第{i+1}页 文本层({len(t)}字符): {t[:80]!r}")

# 图片数（判断是否扫描版）
img_count = 0
for i in range(min(10, len(doc))):
    img_count += len(doc[i].get_images())
print(f"前10页内嵌图片数: {img_count}")
