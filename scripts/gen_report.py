"""生成 UTF-8 审计报告（供人工抽查）"""
import sys
sys.path.insert(0, ".")
from app.recipes import load_recipes

recipes = load_recipes()
lines = []
lines.append(f"共 {len(recipes)} 道菜")
lines.append("=" * 88)
lines.append(f"{'ID':<12}{'菜名':<14}{'菜系':<8}{'时间':<8}{'热量':<7}{'难度':<6}{'份':<4}标签")
lines.append("-" * 88)
for r in recipes:
    tags = "/".join(r["tags"][:3])
    lines.append(f"{r['id']:<12}{r['title']:<14}{r['cuisine']:<8}"
                 f"{r['prep_time_minutes']}+{r['cook_time_minutes']:<5}"
                 f"{r['calories_kcal']:<7}{r['difficulty']:<6}{r['servings']:<4}{tags}")

lines.append("\n" + "=" * 88)
lines.append("⚠️ 热量偏高项（>1500kcal，多为整锅 3-4 人份硬菜，每份实际如下）")
lines.append("-" * 88)
for r in recipes:
    if r["calories_kcal"] > 1500:
        per = r["calories_kcal"] // r["servings"]
        lines.append(f"  {r['id']} {r['title']}: 整锅{r['calories_kcal']}kcal / {r['servings']}人份 = 每份约{per}kcal")

out = "C:/Users/zzy/Desktop/agent/cooking-agent/scripts/audit_report.txt"
open(out, "w", encoding="utf-8").write("\n".join(lines))
print("已生成:", out, f"({len(lines)} 行)")
