"""菜谱库质量审计：自动扫描异常项，供人工抽查
- 热量范围合理性
- 热量 vs 营养分解一致性（kcal ≈ 4*蛋白 + 9*脂肪 + 4*碳水）
- 步骤数量、食材数量
- 输出：完整清单 + 可疑项报告
"""
import sys
sys.path.insert(0, ".")
from app.recipes import load_recipes
from app.nutrition import estimate

recipes = load_recipes()
print(f"共 {len(recipes)} 道菜\n")
print("=" * 100)
print(f"{'ID':<12}{'菜名':<14}{'菜系':<8}{'时间':<8}{'热量':<7}{'难度':<6}{'食材数':<6}标签")
print("-" * 100)
for r in recipes:
    tags = "/".join(r["tags"][:3])
    print(f"{r['id']:<12}{r['title']:<14}{r['cuisine']:<8}"
          f"{r['prep_time_minutes']}+{r['cook_time_minutes']:<5}"
          f"{r['calories_kcal']:<7}{r['difficulty']:<6}"
          f"{len(r['ingredients']):<6}{tags}")

print("\n" + "=" * 100)
print("⚠️ 可疑项扫描")
print("-" * 100)
suspicious = 0
for r in recipes:
    issues = []
    kcal = r["calories_kcal"]
    # 1. 热量范围
    if kcal < 60 or kcal > 1500:
        issues.append(f"热量异常({kcal})")
    # 2. 热量 vs 营养分解一致性（允许 ±30% 误差）
    n = r["nutrition_highlights"]
    per_serving = n["protein_g"] * 4 + n["fat_g"] * 9 + n["carbs_g"] * 4
    servings = r["servings"]
    calc = per_serving * servings
    if calc > 0 and abs(calc - kcal) / kcal > 0.35:
        issues.append(f"热量与营养分解不符(kcal={kcal}, 分解算出≈{int(calc)})")
    # 3. 步骤数
    if len(r["steps"]) < 2:
        issues.append("步骤不足2步")
    # 4. 食材数
    if len(r["ingredients"]) == 0:
        issues.append("无主食材")
    if issues:
        suspicious += 1
        print(f"  {r['id']} {r['title']}: {'; '.join(issues)}")
if suspicious == 0:
    print("  未发现异常项 ✅")
print(f"\n可疑项共 {suspicious} 道 / {len(recipes)} 道")
