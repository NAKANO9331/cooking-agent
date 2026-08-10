"""抽查打印：指定菜谱的完整细节"""
import json
import sys
from pathlib import Path

sys.path.insert(0, ".")
from app.recipes import load_recipes

WANT = ["番茄炒鸡蛋", "青椒肉丝", "肉末茄子",
        "土豆炖牛肉", "蒜蓉粉丝蒸娃娃菜", "酸辣土豆丝",
        "宫保鸡丁", "地三鲜", "清蒸鲈鱼", "麻婆豆腐", "手撕包菜"]
recipes = {r["title"]: r for r in load_recipes()}

for title in WANT:
    r = recipes.get(title)
    if not r:
        print(f"❌ 未找到: {title}")
        continue
    print("=" * 60)
    print(f"【{r['title']}】{r['cuisine']} | 备{r['prep_time_minutes']}分+做{r['cook_time_minutes']}分 | {r['difficulty']} | {r['servings']}人份")
    print(f"描述: {r['description']}")
    print(f"设备: {'、'.join(r['appliances_needed'])}")
    print(f"\n食材（{len(r['ingredients'])}种）:")
    for i in r["ingredients"]:
        print(f"  - {i['name']} {i['amount']}{i['unit']}")
    print(f"调料:")
    for s in r["seasonings"]:
        opt = "（可选）" if s.get("optional") else ""
        print(f"  - {s['name']} {s['amount']}{s['unit']}{opt}")
    print(f"\n步骤:")
    for s in r["steps"]:
        timer = f" [⏲{s['timer_seconds']}秒]" if s.get("timer_seconds") else ""
        tip = f"  💡{s['tip']}" if s.get("tip") else ""
        print(f"  {s['step_number']}. {s['title']}: {s['instruction']}{timer}{tip}")
    n = r["nutrition_highlights"]
    per = r["calories_kcal"] // r["servings"]
    print(f"\n热量: 整锅{r['calories_kcal']}kcal / {r['servings']}人份 = 每份约{per}kcal | 每份蛋白{n['protein_g']}g 碳水{n['carbs_g']}g 脂肪{n['fat_g']}g")
    print(f"标签: {'、'.join(r['tags'])} | verified={r['verified']}")
    print()
