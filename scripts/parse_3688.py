"""3688道家常菜谱 → 结构化菜谱（规则提取为主 + 适量量化映射）

格式特征（每页 1 道）：
  091
  芹香猪肝        ← 菜名（可能在步骤前或后）
    做法
   主料 / 配料
  芹菜\t200 克
   调料
  盐、鸡精\t各适量
  1 步骤... / 2 ...
  难易度 ... 20 分钟

输出：data/recipes/recipe_XXX.json（verified=False, source=3688道家常菜谱）
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.nutrition import estimate

SRC = ROOT / "data" / "source_extracted" / "3688道家常菜谱.txt"
OUT_DIR = ROOT / "data" / "recipes"

# 常见"适量"调料量化规则（克/毫升）
QUANTIFY = {
    "盐": ("3", "g"), "鸡精": ("2", "g"), "味精": ("2", "g"), "白糖": ("5", "g"),
    "糖": ("5", "g"), "生抽": ("15", "ml"), "老抽": ("5", "ml"), "酱油": ("15", "ml"),
    "料酒": ("15", "ml"), "醋": ("10", "ml"), "香油": ("5", "ml"), "麻油": ("5", "ml"),
    "花椒油": ("5", "ml"), "辣椒油": ("10", "ml"), "红油": ("10", "ml"),
    "食用油": ("15", "ml"), "花生油": ("15", "ml"), "植物油": ("15", "ml"), "油": ("15", "ml"),
    "蚝油": ("10", "ml"), "淀粉": ("5", "g"), "水淀粉": ("30", "ml"), "蒜": ("10", "g"),
    "大蒜": ("3", "瓣"), "姜": ("5", "g"), "生姜": ("5", "g"), "葱": ("5", "g"),
    "葱花": ("5", "g"), "花椒": ("2", "g"), "干辣椒": ("5", "g"), "辣椒": ("5", "g"),
    "胡椒粉": ("2", "g"), "五香粉": ("2", "g"), "孜然粉": ("3", "g"), "白芝麻": ("5", "g"),
    "熟白芝麻": ("5", "g"), "豆瓣酱": ("15", "g"), "甜面酱": ("15", "g"), "番茄酱": ("15", "g"),
    "八角": ("2", "颗"), "桂皮": ("3", "g"), "香叶": ("2", "片"), "小葱": ("2", "根"),
    "香菜": ("10", "g"), "高汤": ("300", "ml"), "清水": ("200", "ml"), "水": ("100", "ml"),
    "啤酒": ("330", "ml"), "米酒": ("15", "ml"), "白酒": ("10", "ml"),
}

UNIT_MAP = {"克": "g", "毫升": "ml", "茶匙": "茶匙", "汤匙": "汤匙", "个": "个", "根": "根",
            "块": "块", "颗": "颗", "片": "片", "段": "段", "只": "只", "条": "条", "把": "把"}


def parse_amount(text: str) -> tuple[str, str]:
    """'200 克' → ('200', 'g')；'各适量' → 量化；'适量' → 量化"""
    text = text.strip()
    if text in ("适量", "各适量", "少许", "少量"):
        return None  # 由调料名量化
    m = re.match(r"([\d.]+)\s*(克|毫升|茶匙|汤匙|个|根|块|颗|片|段|只|条|把|g|ml)?", text)
    if m:
        num = m.group(1)
        unit = UNIT_MAP.get(m.group(2) or "", "g")
        return num, unit
    return None


def split_ingredient_names(names: str) -> list[str]:
    """'盐、鸡精' → ['盐', '鸡精']；'姜、蒜头' → ['姜', '蒜头']"""
    names = names.replace("，", "、").replace(",", "、")
    return [n.strip() for n in re.split(r"[、/]", names) if n.strip()]


AMOUNT_RE = re.compile(r"^([\d.]+)\s*(克|毫升|茶匙|汤匙|个|根|块|颗|片|段|只|条|把|g|ml|斤|两)?$")


def parse_item_block(lines: list[str], start: int, end: int) -> list[dict]:
    """解析 主料/调料 区块：兼容 名称\t用量 和 名称\n用量 两种格式"""
    items = []
    pending = None
    for l in lines[start:end]:
        if not l:
            continue
        if "\t" in l:
            names, amount = l.split("\t", 1)
            for n in split_ingredient_names(names):
                parsed = parse_amount(amount)
                if parsed:
                    items.append({"name": n, "amount": parsed[0], "unit": parsed[1]})
                else:
                    items.append({"name": n, "amount": "1", "unit": "份", "_quant": True})
            pending = None
            continue
        m = AMOUNT_RE.match(l)
        if m and pending:
            # 上一行是名称，这一行是用量
            unit = UNIT_MAP.get(m.group(2) or "", "g")
            for n in split_ingredient_names(pending):
                items.append({"name": n, "amount": m.group(1), "unit": unit})
            pending = None
        elif "适量" in l or "少许" in l:
            # 调料整行："生抽、白糖、香油、蒜各适量"
            names = re.split(r"[、，,/]", re.sub(r"(各?适量|少许|少量)$", "", l))
            for n in names:
                n = n.strip()
                if not n:
                    continue
                q = QUANTIFY.get(n)
                if q:
                    items.append({"name": n, "amount": q[0], "unit": q[1]})
                else:
                    items.append({"name": n, "amount": "2", "unit": "g", "_quant": True})
            pending = None
        else:
            pending = l
    # 末尾残留名称（无用量）
    if pending:
        for n in split_ingredient_names(pending):
            items.append({"name": n, "amount": "1", "unit": "份", "_quant": True})
    return items


def extract_recipe(page_text: str, idx: int) -> dict | None:
    """提取单页菜谱"""
    lines = [l.strip() for l in page_text.split("\n") if l.strip()]
    if not lines:
        return None

    # 去掉页标记和广告/编号
    lines = [l for l in lines if not l.startswith("<!--") and "www.dayanzai.me" not in l
             and not re.fullmatch(r"\d{1,4}", l) and l not in ("做法", "扫", "码", "看", "视", "频")]

    # 找菜名：跳过编号/步骤/区块标记，取第一个短行（<=14字，不含动词/标点）
    title = None
    for i, l in enumerate(lines[:10]):
        if l in ("主料", "调料", "配料", "准备", "制作关键", "推荐理由", "保健功效", "难易度"):
            continue
        if re.fullmatch(r"\d{1,4}", l):
            continue
        if re.match(r"^\d+[.、．]?\s", l):  # 步骤行
            continue
        if re.match(r"^[\d.]+\s*(克|毫升|茶匙|汤匙|个|根|块|颗|片|段|只|条|把|斤|两)?$", l):
            continue
        if len(l) > 14:  # 步骤句通常较长
            continue
        if re.search(r"[洗净切放将加焯煮拌蒸炒煸煎炖烧倒取盛装捞|。，、]", l):
            continue
        title = l
        break
    if not title:
        return None

    # 区块边界
    ingredients, seasonings = [], []
    steps = []
    section = None
    section_start = None
    for i, l in enumerate(lines):
        if l in ("主料", "配料"):
            if section == "ing" and section_start is not None:
                ingredients += parse_item_block(lines, section_start, i)
            section, section_start = "ing", i + 1
            continue
        if l == "调料":
            if section == "ing" and section_start is not None:
                ingredients += parse_item_block(lines, section_start, i)
            if section == "seasoning" and section_start is not None:
                seasonings += parse_item_block(lines, section_start, i)
            section, section_start = "seasoning", i + 1
            continue
        if l in ("准备", "制作关键", "推荐理由", "保健功效", "难易度") or l.startswith("扫"):
            if section == "ing" and section_start is not None:
                ingredients += parse_item_block(lines, section_start, i)
            if section == "seasoning" and section_start is not None:
                seasonings += parse_item_block(lines, section_start, i)
            section, section_start = None, None
            continue
        if re.fullmatch(r"\d+ 分钟|\d+分钟", l):
            if section == "ing" and section_start is not None:
                ingredients += parse_item_block(lines, section_start, i)
            if section == "seasoning" and section_start is not None:
                seasonings += parse_item_block(lines, section_start, i)
            section, section_start = None, None
            continue
        if re.match(r"^\d+\.?\s", l):
            if section == "ing" and section_start is not None:
                ingredients += parse_item_block(lines, section_start, i)
            if section == "seasoning" and section_start is not None:
                seasonings += parse_item_block(lines, section_start, i)
            section, section_start = None, None
            steps.append(re.sub(r"^\d+\.?\s*", "", l))
            continue
        if re.fullmatch(r"\d+ 分钟|\d+分钟", l):
            section, section_start = None, None
            continue
    # 收尾
    if section == "ing" and section_start is not None:
        ingredients += parse_item_block(lines, section_start, len(lines))
    if section == "seasoning" and section_start is not None:
        seasonings += parse_item_block(lines, section_start, len(lines))

    if not ingredients and not seasonings:
        return None

    return {"title": title, "ingredients": ingredients, "seasonings": seasonings, "steps": steps}


def build_recipe(rec: dict, idx: int) -> dict:
    est = estimate([{"name": i["name"], "amount": i["amount"], "unit": i["unit"]} for i in rec["ingredients"]]
                   + [{"name": s["name"], "amount": s["amount"], "unit": s["unit"]} for s in rec["seasonings"]])
    steps = [{"step_number": i + 1, "title": f"步骤{i + 1}", "instruction": s,
              "timer_seconds": 0, "tip": ""} for i, s in enumerate(rec["steps"][:12])]
    if not steps:
        return None
    return {
        "id": f"recipe_{idx:03d}", "title": rec["title"],
        "description": f"选自《3688道家常菜谱》", "cuisine": "家常菜",
        "prep_time_minutes": 5, "cook_time_minutes": 10, "difficulty": "简单",
        "calories_kcal": est["kcal"],
        "appliances_needed": ["炒锅", "燃气灶"], "servings": 2,
        "ingredients": rec["ingredients"], "seasonings": rec["seasonings"],
        "steps": steps,
        "nutrition_highlights": {"protein_g": round(est["protein_g"] / 2, 1),
                                 "carbs_g": round(est["carbs_g"] / 2, 1),
                                 "fat_g": round(est["fat_g"] / 2, 1)},
        "substitutions": [], "tags": ["家常菜", "3688"],
        "source": "3688道家常菜谱", "verified": False,
        "_unknown": est["unknown"], "_quant": any(i.get("_quant") for i in rec["ingredients"] + rec["seasonings"]),
    }


def main():
    text = SRC.read_text(encoding="utf-8")
    pages = re.split(r"<!-- 第\d+页 -->", text)
    pages = [p for p in pages if len(p.strip()) > 30]

    existing = {}
    for f in OUT_DIR.glob("recipe_*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            existing[d["title"]] = d["id"]
        except Exception:
            pass

    next_idx = max((int(v.split("_")[1]) for v in existing.values()), default=0) + 1
    ok, skip, errors = 0, 0, 0
    quant_ok = 0

    for page in pages:
        try:
            rec = extract_recipe(page, 0)
            if not rec:
                continue
            if rec["title"] in existing:
                skip += 1
                continue
            recipe = build_recipe(rec, next_idx)
            if recipe is None:
                skip += 1
                continue
            # 未知食材不跳过：剔除未知项，营养按已知食材计算（菜谱数据保留）
            if recipe["_unknown"]:
                recipe["_unknown_note"] = recipe["_unknown"]
            has_quant = recipe.pop("_quant")
            recipe.pop("_unknown")
            (OUT_DIR / f"{recipe['id']}.json").write_text(
                json.dumps(recipe, ensure_ascii=False, indent=2), encoding="utf-8")
            existing[recipe["title"]] = recipe["id"]
            next_idx += 1
            ok += 1
            if has_quant:
                quant_ok += 1
        except Exception as e:
            errors += 1

    print(f"解析完成: 成功 {ok} 道 | 跳过 {skip} | 错误 {errors}")
    print(f"含'适量'待量化: {quant_ok} 道（已按规则映射，未映射的用 2g 兜底）")


if __name__ == "__main__":
    main()
