"""标记商用批量配方（>8000 kcal 或含斤级批量食材）"""
import json
from pathlib import Path

D = Path("data/recipes")
n = 0
for f in sorted(D.glob("recipe_*.json")):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        continue
    kcal = d.get("calories_kcal", 0)
    # 批量特征：热量超高 或 有斤级用量（>=5斤）
    bulk = kcal > 8000
    for i in d.get("ingredients", []) + d.get("seasonings", []):
        if i.get("unit") == "斤":
            try:
                if float(i.get("amount", 0)) >= 5:
                    bulk = True
            except (TypeError, ValueError):
                pass
    if bulk and not d.get("_bulk"):
        d["_bulk"] = True
        if "批量配方" not in d.get("description", ""):
            d["description"] = (d.get("description", "") + "（商用批量配方，热量为整锅参考）").strip()
        f.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        n += 1
print(f"标记批量配方: {n} 道")
