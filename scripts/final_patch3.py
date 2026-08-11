"""最后一轮低频映射 + 重算"""
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from app.nutrition import estimate

p = "app/nutrition.py"
t = open(p, encoding="utf-8").read()
last = '''    "四川麻辣火锅料": "豆瓣酱", "麻辣火锅料": "豆瓣酱",
    "绿芥膏": "芥末", "青芥辣": "芥末",
    "银芽": "绿豆芽", "银芽段": "绿豆芽",
    "红杭椒圈": "红椒", "红朝天椒": "红椒", "红米椒": "红椒",
    "嫩豆荚": "荷兰豆",
    "猪肥膘": "猪五花", "肥膘肉": "猪五花",
    "海鳗": "鳗鱼", "鳗鲡": "鳗鱼",
    "独活": "当归", "三叶芹": "芹菜", "鸭儿芹": "芹菜",
    "甜桃": "桃子", "水蜜桃": "桃子",
    "红心萝卜": "心里美萝卜", "红萝卜丝": "胡萝卜",
    "鲜加吉鱼": "加吉鱼", "加吉鱼块": "加吉鱼", "加吉鱼汤": "高汤", "加吉鱼": "加吉鱼",
    "黑鱼片": "黑鱼", "乌鱼片": "黑鱼",
    "马鲛鱼": "马鲛鱼", "马鲛鱼中段": "马鲛鱼",
    "金线鱼": "金线鱼", "黄线鱼": "金线鱼",
'''
if '"四川麻辣火锅料"' in t:
    print("已存在")
else:
    anchor = '    "扣仁": "白蔻",\n'
    if anchor in t:
        t = t.replace(anchor, anchor + last.rstrip("\n") + "\n")
        open(p, "w", encoding="utf-8", newline="\n").write(t)
        print("低频映射已补")
    else:
        print("⚠️ 锚点缺失")

# 补加吉鱼/金线鱼/马鲛鱼条目
NUT = Path("data/nutrition/food_nutrition.json")
data = json.loads(NUT.read_text(encoding="utf-8"))
for name, kcal, pro, fat, carb in [
    ("加吉鱼", 100, 18.0, 3.0, 0.5), ("马鲛鱼", 155, 21.0, 7.5, 0.5),
    ("金线鱼", 100, 18.0, 2.5, 0.5), ("兔肉", 102, 19.7, 2.2, 0.9),
    ("河豚", 100, 17.0, 2.0, 1.0), ("鲶鱼", 103, 17.3, 3.7, 0.0),
    ("鳜鱼", 108, 19.9, 3.2, 0.0), ("牛肝菌", 25, 2.5, 0.3, 3.5),
    ("鸡油菌", 25, 2.0, 0.5, 3.0), ("松露", 40, 3.0, 1.0, 5.0),
    ("鱼肚", 340, 76.0, 0.2, 1.0), ("猪尾巴", 320, 17.0, 28.0, 0.0),
    ("黑椒汁", 100, 2.0, 3.0, 15.0), ("沙虫", 91, 18.3, 0.1, 4.1),
    ("猪油渣", 600, 5.0, 60.0, 3.0),
]:
    if name not in data:
        data[name] = {"kcal": kcal, "protein_g": pro, "fat_g": fat, "carbs_g": carb}
NUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
print("条目补充完成")

# 重算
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
for name, c in cnt.most_common(20):
    print(f"  {name}: {c}")
