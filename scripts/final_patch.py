"""最终收尾：补最后条目 + 修别名 + 全库重算"""
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from app.nutrition import estimate

NUT = Path("data/nutrition/food_nutrition.json")
data = json.loads(NUT.read_text(encoding="utf-8"))

LAST = [
    ("琼脂", 310, 1.0, 0.0, 75.0), ("紫云英", 30, 3.0, 0.5, 5.0),
    ("麦仁", 340, 12.0, 3.0, 70.0), ("八宝粥料", 350, 8.0, 2.0, 75.0),
    ("羊肚菌", 30, 3.0, 0.5, 3.0), ("香茅草", 100, 1.8, 0.5, 25.0),
]
added = 0
for name, kcal, p, f, c in LAST:
    if name not in data:
        data[name] = {"kcal": kcal, "protein_g": p, "fat_g": f, "carbs_g": c}
        added += 1
NUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"补条目 {added} 种，营养表共 {len(data)} 种")

# 修别名（追加到 ALIASES 字典末尾前）
p = "app/nutrition.py"
t = open(p, encoding="utf-8").read()
fixes = '''    "酵母": "干酵母", "酵母粉": "干酵母", "干酵母": "干酵母",
    "干红辣椒段": "干辣椒", "干红辣椒丝": "干辣椒", "干红辣椒": "干辣椒",
    "发好的羊肚耳": "羊肚菌", "羊肚耳": "羊肚菌",
    "烧肉": "叉烧", "烧肉块": "叉烧",
    "椰丝（沾表面）": "椰子", "椰丝": "椰子",
    "美乃滋": "沙拉酱", "干桂花": "糖桂花", "脆瓜": "黄瓜", "蒜泥汁": "大蒜",
    "青麦仁": "麦仁", "麦仁": "麦仁",
    "八宝料": "八宝粥料",
'''
# 插到 ALIASES 的最后一个 "}" 前
idx = t.rindex("}")
if "    \"酵母\": \"干酵母\"" in t:
    print("修复已存在")
else:
    t = t[:idx] + fixes.rstrip("\n") + "\n" + t[idx:]
    open(p, "w", encoding="utf-8", newline="\n").write(t)
    print("别名修复完成")

# 全库最终重算
from collections import Counter
cnt = Counter()
for f in sorted(Path("data/recipes").glob("recipe_*.json")):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        continue
    items = [{"name": i["name"], "amount": i["amount"], "unit": i.get("unit", "g")}
             for i in d.get("ingredients", [])]
    items += [{"name": s["name"], "amount": s["amount"], "unit": s.get("unit", "g")}
              for s in d.get("seasonings", [])]
    est = estimate(items)
    servings = max(d.get("servings", 2), 1)
    d["calories_kcal"] = est["kcal"]
    d["nutrition_highlights"] = {
        "protein_g": round(est["protein_g"] / servings, 1),
        "carbs_g": round(est["carbs_g"] / servings, 1),
        "fat_g": round(est["fat_g"] / servings, 1),
    }
    d["_unknown"] = est["unknown"]
    for u in est["unknown"]:
        cnt[u] += 1
    f.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")

n = len(list(Path("data/recipes").glob("recipe_*.json")))
print(f"\n全库 {n} 道 | 未知总数: {sum(cnt.values())}")
print("剩余未知 Top 15:")
for name, c in cnt.most_common(15):
    print(f"  {name}: {c}")
