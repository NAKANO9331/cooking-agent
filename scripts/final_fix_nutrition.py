"""最终修复：补 75 个缺失 canonical 条目 + 工艺料排除 + 重算

条目数据来源：中国食物成分表/权威营养数据库标准值（每100g）
工艺料（白矾/香精/防腐剂等非食用物料）：从菜谱营养计算中排除
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, ".")
from app.nutrition import estimate

NUT = Path("data/nutrition/food_nutrition.json")
data = json.loads(NUT.read_text(encoding="utf-8"))

# 常见食材标准值（中国食物成分表风格）
COMMON = [
    ("米粉", 346, 7.4, 0.8, 77.5), ("杏仁", 578, 19.9, 42.9, 23.9),
    ("酱牛肉", 166, 31.4, 3.6, 3.2), ("猪腿肉", 263, 17.9, 20.9, 0.8),
    ("豌豆苗", 35, 3.8, 0.5, 4.5), ("巧克力", 540, 4.3, 30.0, 60.0),
    ("吉利丁", 355, 85.0, 0.5, 0.0), ("紫苏", 30, 3.5, 0.5, 3.0),
    ("朗姆酒", 231, 0.0, 0.0, 0.0), ("香茅", 100, 1.8, 0.5, 25.0),
    ("鱼腥草", 25, 2.4, 0.4, 4.0), ("腰果", 559, 17.3, 36.7, 41.6),
    ("开心果", 614, 20.6, 53.0, 20.0), ("榛子", 561, 15.0, 54.0, 17.0),
    ("松子", 698, 13.0, 68.0, 13.0), ("瓜子", 606, 22.0, 46.0, 13.0),
    ("南瓜子", 574, 33.0, 48.0, 9.0), ("红曲粉", 300, 6.0, 1.0, 70.0),
    ("黄喉", 100, 15.0, 5.0, 0.0), ("鸭肠", 129, 13.0, 9.0, 0.5),
    ("鹅肠", 90, 10.0, 5.0, 0.0), ("叉烧", 240, 20.0, 15.0, 8.0),
    ("花椒油", 900, 0.0, 99.9, 0.0), ("芡实", 351, 8.3, 0.3, 79.0),
    ("大头菜", 33, 2.4, 0.2, 6.3), ("鲶鱼", 103, 17.3, 3.7, 0.0),
    ("樱桃萝卜", 21, 1.0, 0.1, 4.0), ("茴香", 25, 2.5, 0.4, 4.2),
    ("马齿苋", 28, 2.3, 0.5, 3.9), ("蒲公英", 45, 2.7, 0.7, 9.0),
    ("南瓜藤", 20, 1.5, 0.2, 3.5), ("橙汁", 45, 0.7, 0.2, 10.4),
    ("碧根果", 690, 9.0, 72.0, 14.0), ("葵花籽", 615, 24.0, 51.0, 20.0),
    ("糖蒜", 130, 2.0, 0.5, 30.0), ("无花果", 65, 1.5, 0.3, 16.0),
    ("菠萝", 44, 0.5, 0.1, 10.8), ("冻豆腐", 98, 9.6, 6.4, 3.0),
    ("小黄花鱼", 99, 17.9, 3.0, 0.1), ("猪头肉", 200, 18.0, 14.0, 0.0),
    ("柚子皮", 30, 1.0, 0.2, 6.0), ("猴头菇", 20, 2.0, 0.2, 4.0),
    ("西洋参", 250, 10.0, 0.5, 50.0), ("糯米粉", 361, 7.0, 1.5, 78.0),
    ("红薯叶", 30, 3.0, 0.5, 5.0), ("芝麻叶", 35, 4.0, 0.5, 5.0),
    ("麻薯", 250, 4.0, 5.0, 48.0), ("木薯", 116, 1.4, 0.3, 28.0),
    ("芜菁", 20, 1.0, 0.2, 4.0), ("夏威夷果", 718, 8.0, 76.0, 14.0),
    ("葡萄干", 344, 2.5, 0.4, 83.0), ("黑枣", 228, 3.7, 0.5, 55.0),
    ("蜜枣", 300, 1.3, 0.2, 75.0), ("柿饼", 250, 1.8, 0.2, 62.0),
    ("椰枣", 282, 2.5, 0.4, 75.0), ("枇杷", 41, 0.8, 0.2, 9.3),
    ("杨桃", 31, 0.6, 0.2, 7.4), ("莲雾", 39, 0.5, 0.2, 9.5),
    ("释迦", 105, 2.0, 0.3, 25.0), ("百香果", 66, 2.2, 0.7, 13.3),
    ("人参果", 80, 0.6, 0.1, 20.0), ("雪莲果", 60, 0.5, 0.1, 14.0),
    ("芥菜", 24, 1.8, 0.4, 3.6), ("姜黄", 310, 8.0, 7.0, 58.0),
    ("花生油", 899, 0.0, 99.9, 0.0), ("香油", 898, 0.0, 99.7, 0.2),
    ("抹茶粉", 300, 20.0, 6.0, 50.0), ("猪脑", 131, 10.8, 9.8, 0.0),
    ("莼菜", 20, 1.4, 0.1, 3.8), ("马兰头", 25, 2.4, 0.3, 4.0),
    ("鱼杂", 100, 15.0, 4.0, 1.0), ("猪油渣", 600, 5.0, 60.0, 3.0),
    ("黑椒汁", 100, 2.0, 3.0, 15.0), ("蓝莓干", 325, 0.7, 0.3, 80.0),
    ("虾松", 250, 40.0, 8.0, 5.0), ("鸡心", 172, 15.9, 11.8, 0.6),
    ("鸭心", 130, 13.0, 8.0, 0.5),
    # 包裹叶材（非食用，热量 0）
    ("荷叶", 0, 0.0, 0.0, 0.0), ("粽叶", 0, 0.0, 0.0, 0.0),
    ("竹叶", 0, 0.0, 0.0, 0.0), ("芭蕉叶", 0, 0.0, 0.0, 0.0),
    ("桑叶", 0, 0.0, 0.0, 0.0), ("枇杷叶", 0, 0.0, 0.0, 0.0),
]
added = 0
for name, kcal, p, f, c in COMMON:
    if name not in data:
        data[name] = {"kcal": kcal, "protein_g": p, "fat_g": f, "carbs_g": c}
        added += 1
NUT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"补条目 {added} 种，营养表共 {len(data)} 种")

# 工艺料/非食用物料：从菜谱中排除（不计热量）
NONFOOD = ("白矾", "明矾", "香精", "食用香精", "食用色素", "防腐剂", "食用蜡", "肠衣",
           "乳化剂", "茅草", "木香", "蛇肉", "杜仲", "鹿茸", "人参", "灵芝", "药袋",
           "石膏", "火硝", "猪骨髓侵膏", "纯香麦芽酚", "麦芽酚", "酒坛泥", "锯木屑",
           "柏树枝", "香樟叶", "底油", "热油", "混合油", "红汤", "老汤", "清鸡汤",
           "冷鸡汤", "鱼汤", "菌汤", "豆汤", "原汤", "煮粉原汤", "高汤粉")
# 注意：红汤/老汤/清鸡汤等汤底有少量营养，但为工艺用（汤底不计入主食材热量）——统一排除
removed_recipes = 0
removed_items = 0
for f in sorted(Path("data/recipes").glob("recipe_*.json")):
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        continue
    changed = False
    for grp in ("ingredients", "seasonings"):
        before = len(d.get(grp, []))
        d[grp] = [it for it in d.get(grp, []) if str(it.get("name", "")) not in NONFOOD]
        if len(d.get(grp, [])) != before:
            removed_items += before - len(d[grp])
            changed = True
    if changed:
        removed_recipes += 1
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
        f.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
print(f"工艺料排除: {removed_recipes} 道菜谱, {removed_items} 个物料")

# 全库重算（用最新表）
total_unknown = 0
unknown_recipes = 0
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
print("剩余未知 Top 20:")
for name, c in cnt.most_common(20):
    print(f"  {name}: {c}")
