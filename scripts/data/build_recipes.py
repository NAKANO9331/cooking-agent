"""结构化菜谱生成流水线：菜谱定义 → 营养自动计算 → schema 校验 → 写入 JSON

用法：python scripts/data/build_recipes.py [--force]

菜谱定义在 scripts/data/recipe_catalog.py（人工维护，本脚本保证数据质量）：
- 营养值（calories/nutrition_highlights）由 app/recommend/nutrition.py 按成分表自动计算
- 自动校验：字段齐全 / 无"少许、适量"等模糊量词 / 营养可计算
- 输出 data/recipes/recipe_XXX.json，verified=False（待人工抽查）
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.recommend.nutrition import estimate

FUZZY_WORDS = ["少许", "适量", "若干", "一点", "少量", "若干量", "酌情", "约"]

# 已人工抽查通过的菜（抽查后加入，build 时标 verified=True）
VERIFIED_TITLES = {
    "番茄炒鸡蛋", "青椒肉丝", "肉末茄子", "土豆炖牛肉", "蒜蓉粉丝蒸娃娃菜",
    "酸辣土豆丝", "宫保鸡丁", "地三鲜", "清蒸鲈鱼", "麻婆豆腐", "手撕包菜",
}


def validate(recipe: dict) -> list[str]:
    """校验一道菜定义，返回错误列表（空=通过）"""
    errors = []
    title = recipe.get("title", "")
    if not title:
        errors.append("缺 title")
    for field in ("cuisine", "difficulty", "appliances", "ingredients", "seasonings", "steps"):
        if field not in recipe:
            errors.append(f"缺 {field}")
    if recipe.get("difficulty") not in ("简单", "中等", "困难"):
        errors.append("difficulty 必须是 简单/中等/困难")
    # 模糊量词检查：只查食材/调料的 amount 字段（描述/步骤里的"一点/约"不算）
    for item in recipe.get("ingredients", []) + recipe.get("seasonings", []):
        amount = str(item[1])
        for w in FUZZY_WORDS:
            if w in amount:
                errors.append(f"{item[0]} 含模糊量词「{w}」")
                break
    # 食材/调料格式
    for item in recipe.get("ingredients", []):
        if len(item) != 3:
            errors.append(f"食材格式错: {item}")
    for item in recipe.get("seasonings", []):
        if len(item) not in (3, 4):
            errors.append(f"调料格式错: {item}")
    return errors


def compute_nutrition(recipe: dict) -> dict:
    """按成分表计算整道菜营养（食材+调料）"""
    items = []
    for name, amount, unit in recipe["ingredients"]:
        items.append({"name": name, "amount": amount, "unit": unit})
    for s in recipe["seasonings"]:
        items.append({"name": s[0], "amount": s[1], "unit": s[2]})
    est = estimate(items)
    servings = max(recipe.get("servings", 2), 1)
    return {
        "calories_kcal": est["kcal"],
        "nutrition_highlights": {
            "protein_g": round(est["protein_g"] / servings, 1),
            "carbs_g": round(est["carbs_g"] / servings, 1),
            "fat_g": round(est["fat_g"] / servings, 1),
        },
        "_unknown_ingredients": est["unknown"],
    }


def to_recipe_json(recipe: dict, idx: int) -> dict:
    """转成 SCHEMA.md 的完整 JSON 结构"""
    nut = compute_nutrition(recipe)
    return {
        "id": f"recipe_{idx:03d}",
        "title": recipe["title"],
        "description": recipe.get("description", ""),
        "cuisine": recipe["cuisine"],
        "prep_time_minutes": recipe["prep"],
        "cook_time_minutes": recipe["cook"],
        "difficulty": recipe["difficulty"],
        "calories_kcal": nut["calories_kcal"],
        "appliances_needed": recipe["appliances"],
        "servings": recipe.get("servings", 2),
        "ingredients": [
            {"name": n, "amount": a, "unit": u, "category": recipe.get("categories", {}).get(n, "其他")}
            for n, a, u in recipe["ingredients"]
        ],
        "seasonings": [
            {"name": n, "amount": a, "unit": u, "optional": bool(o)} if len(s) == 4
            else {"name": n, "amount": a, "unit": u}
            for s in recipe["seasonings"]
            for n, a, u, *o in [s]
        ],
        "steps": [
            {"step_number": i + 1, "title": t, "instruction": ins,
             "timer_seconds": timer, "tip": tip}
            for i, (t, ins, timer, tip) in enumerate(recipe["steps"])
        ],
        "nutrition_highlights": nut["nutrition_highlights"],
        "_unknown_ingredients": nut["_unknown_ingredients"],
        "substitutions": recipe.get("substitutions", []),
        "tags": recipe.get("tags", []),
        "source": recipe.get("source", "人工整理"),
        "verified": recipe.get("verified", recipe["title"] in VERIFIED_TITLES),
    }


def main():
    force = "--force" in sys.argv
    sys.path.insert(0, str(ROOT / "scripts" / "data"))
    from recipe_catalog import RECIPES

    out_dir = ROOT / "data" / "recipes"
    out_dir.mkdir(parents=True, exist_ok=True)

    ok, skipped = 0, []
    for idx, recipe in enumerate(RECIPES, 1):
        errors = validate(recipe)
        if errors:
            skipped.append((recipe.get("title", f"#{idx}"), errors))
            continue
        data = to_recipe_json(recipe, idx)
        if data["_unknown_ingredients"]:
            skipped.append((recipe["title"], [f"营养未知食材: {data['_unknown_ingredients']}"]))
            continue
        data.pop("_unknown_ingredients")
        (out_dir / f"{data['id']}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        ok += 1

    print(f"生成成功: {ok} 道 | 跳过: {len(skipped)} 道")
    for title, errs in skipped[:20]:
        print(f"  ⚠️ {title}: {'; '.join(errs)}")


if __name__ == "__main__":
    main()
