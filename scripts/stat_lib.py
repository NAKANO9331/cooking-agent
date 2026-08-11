"""库统计"""
import json
from collections import Counter
from pathlib import Path

files = sorted(Path("data/recipes").glob("recipe_*.json"))
srcs = Counter()
for f in files:
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        srcs[d.get("source", "?")] += 1
    except Exception:
        pass
print(f"菜谱总数: {len(files)}")
for k, v in sorted(srcs.items(), key=lambda x: -x[1]):
    print(f"  {k}: {v}")
print(f"知识库: {len(list(Path('data/kitchen_knowledge').glob('*.json')))} 条")
