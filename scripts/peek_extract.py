"""抽查提取内容质量"""
import pathlib

OUT = pathlib.Path(r"C:\Users\zzy\Desktop\agent\cooking-agent\data\source_extracted")

for name in ["三十六种凉菜调味汁配方.txt", "香肠_哈尔滨红肠原料配方.txt", "酒店招牌凉菜100款 .txt"]:
    p = OUT / name
    if not p.exists():
        continue
    text = p.read_text(encoding="utf-8")
    print(f"===== {name} ({len(text)} 字符) =====")
    print(text[:600])
    print("...\n")
