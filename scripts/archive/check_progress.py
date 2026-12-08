"""验证输出推进"""
import json
from pathlib import Path

d = Path("data/recipes")
n = sum(1 for f in d.glob("recipe_*.json") if "3688" in f.read_text(encoding="utf-8", errors="ignore"))
k = len(list(Path("data/kitchen_knowledge").glob("*.json")))
p = json.load(open("data/source_extracted/ocr_progress.json", encoding="utf-8"))
print(f"3688 菜谱: {n} 道 | 知识: {k} 条")
print("OCR:", {kk: vv.get("done_pages", vv.get("done", 0)) for kk, vv in p.items()})
