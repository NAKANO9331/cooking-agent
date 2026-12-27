"""备菜流水线 Prep Checklist：下锅前统一洗切/腌制/调汁

输入：已选菜谱列表（matched_recipes）
输出：按"备菜工序"分组的时间线清单（洗切 → 腌制/泡发 → 调汁 → 开火）
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# 食材预处理工序关键词
WASH = ("洗", "冲洗", "泡", "焯", "汆")
CUT = ("切", "切片", "切丝", "切块", "切段", "切丁", "剁", "拍", "撕")
MARINATE = ("腌", "码味", "上浆", "抓匀", "入味", "泡发", "浸泡")
SAUCE = ("调", "汁", "碗芡", "兑")


def build_prep_checklist(recipes: list[dict]) -> dict:
    """生成备菜流水线清单

    recipes: 选中的菜谱列表（含 ingredients/seasonings/steps）
    返回: {groups: [{name, items: [...]}], timeline: [...]}
    """
    groups = {
        "① 洗切备料": [],
        "② 腌制/泡发": [],
        "③ 调汁/备调料": [],
        "④ 开火烹饪": [],
    }
    timeline = []

    for rec in recipes:
        title = rec.get("title", "")
        # 从步骤里提取备菜动作
        for step in rec.get("steps", []):
            inst = step.get("instruction", "")
            if not inst:
                continue
            if any(k in inst for k in ("腌", "码味", "上浆", "泡发", "浸泡")):
                groups["② 腌制/泡发"].append(f"{title}：{inst[:40]}")
            elif any(k in inst for k in ("洗", "焯", "汆")):
                groups["① 洗切备料"].append(f"{title}：{inst[:40]}")
            elif any(k in inst for k in ("切", "剁", "拍", "撕")):
                groups["① 洗切备料"].append(f"{title}：{inst[:40]}")
            elif any(k in inst for k in ("调", "汁", "碗芡")):
                groups["③ 调汁/备调料"].append(f"{title}：{inst[:40]}")
            else:
                groups["④ 开火烹饪"].append(f"{title}：{inst[:40]}")

    # 按工序生成时间线（合并去重）
    for gname, items in groups.items():
        seen = set()
        for it in items:
            if it not in seen:
                seen.add(it)
                timeline.append({"phase": gname, "task": it})

    return {
        "groups": [{"name": k, "items": v} for k, v in groups.items() if v],
        "timeline": timeline,
        "total_tasks": len(timeline),
    }


def build_master_timeline(recipes: list[dict]) -> dict:
    """多菜同烹 Master Timeline：估算各菜时间窗口，规划并行烹饪顺序

    简化模型：
    - 每道菜 prep_time（备菜）+ cook_time（烹饪）
    - 建议：先统一备菜（所有洗切/腌制），再按烹饪时长从长到短开火
    """
    plan = []
    for rec in recipes:
        prep = rec.get("prep_time_minutes", 5)
        cook = rec.get("cook_time_minutes", 10)
        plan.append({
            "title": rec.get("title", ""),
            "prep_min": prep,
            "cook_min": cook,
            "total_min": prep + cook,
            "advice": f"先备菜{prep}分钟，再烹饪{cook}分钟",
        })
    plan.sort(key=lambda p: -p["cook_min"])  # 烹饪时间长的先开火
    total_prep = max(p["prep_min"] for p in plan) if plan else 0
    return {
        "plan": plan,
        "strategy": f"统一备菜约 {total_prep} 分钟 → 按烹饪时长从长到短依次开火（多灶台并行）",
        "total_minutes": max(p["total_min"] for p in plan) if plan else 0,
    }


if __name__ == "__main__":
    import json
    import sys
    sys.path.insert(0, ".")
    from app.recommend.recipes import find_by_title, load_recipes
    recs = find_by_title("番茄")[:1] + find_by_title("鸡蛋")[:1]
    out = build_prep_checklist(recs)
    print(json.dumps(out, ensure_ascii=False, indent=1)[:800])
