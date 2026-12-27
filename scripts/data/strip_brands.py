"""菜谱与厨艺知识去品牌名：只删品牌、保留品名（「李锦记蒸鱼豉油」→「蒸鱼豉油」）

  python scripts/data/strip_brands.py          # 改写菜谱、厨艺知识、代换字典，并同步资料库 recipes 表
  python scripts/data/strip_brands.py --check  # 只检查，有残留品牌名时 exit 1

规则按顺序套用（长的在前）。地理名称不算品牌，保留：郫县豆瓣、镇江香醋、永川豆豉、普宁豆酱…
「味极鲜」「一品鲜」「面条鲜」是多家都在用的酱油类别名，也保留。
改完要重建 RAG 索引（python -m app.retrieval.rag）并重启服务（菜谱有内存缓存）。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
RECIPES = ROOT / "data" / "recipes"
KNOWLEDGE = ROOT / "data" / "kitchen_knowledge"
SUBSTITUTIONS = ROOT / "data" / "substitutions.json"
# 代换字典是自订排版，直接替换文字（「老干妈」是豆瓣酱的替代选项）
SUBSTITUTION_REPLACE = [('"老干妈"', '"油辣椒"')]

REPLACE = [
    # 整句改写（介绍品牌的小撇步／描述）
    ("槐茂酱油为保定特产，风味独特", "用保定当地的酱油，风味更道地"),
    ("中坝口蘑酱油产于四川江油，", "口蘑酱油"),
    ("搭配槐茂酱油和醋", "搭配酱油和醋"),
    ("美极肉干", "鲜味肉干"),
    # 删掉品牌后剩下的字不成品名的：换成通用名
    ("美极鲜椒酱油", "鲜椒酱油"), ("美极鲜味汁", "鲜味汁"), ("美极鲜酱油", "鲜酱油"), ("美极鲜", "鲜味汁"),
    ("东古一品鲜酱油", "一品鲜酱油"), ("东古一品鲜", "一品鲜酱油"),
    ("味达美酱油", "味极鲜酱油"), ("味达美", "味极鲜酱油"),
    ("辣妹子酱", "辣椒酱"), ("辣妹子", "辣椒酱"),
    ("老干妈风味豆豉", "风味豆豉"), ("老干妈豆豉", "风味豆豉"), ("老干妈辣酱", "辣酱"),
    ("60°三花米酒", "60°米酒"), ("三花米酒", "米酒"),
    ("春发牌8388排骨增香粉", "排骨增香粉"), ("日本樱城牌大米", "日本大米"), ("风筝牌", ""),
    ("槐茂醋", "醋"), ("保宁醋", "醋"),
    # 品牌 + 品名：只删品牌
    ("李锦记", ""), ("龙牌", ""), ("海天", ""), ("六月鲜", ""), ("大王酱油", "酱油"), ("鲁味鲜", ""),
    ("槐茂", ""), ("致美斋", ""), ("中坝", ""), ("古越龙山", ""), ("六必居", ""), ("恒顺", ""),
    ("财神", ""), ("阿香婆", ""), ("鼎丰", ""), ("锦珍", ""), ("六月香", ""),
]
BRANDS = ["李锦记", "美极", "东古", "味达美", "龙牌", "海天", "六月鲜", "大王酱油", "鲁味鲜", "槐茂", "致美斋",
          "中坝", "古越龙山", "六必居", "恒顺", "财神", "辣妹子", "阿香婆", "鼎丰", "锦珍", "六月香", "老干妈",
          "三花", "保宁", "樱城", "风筝牌", "春发", "牌"]
ALLOW = ["金牌"]   # 「金牌扒鸡」：形容词，不是品牌


def _fix(obj):
    if isinstance(obj, str):
        for old, new in REPLACE:
            obj = obj.replace(old, new)
        return obj
    if isinstance(obj, list):
        return [_fix(x) for x in obj]
    if isinstance(obj, dict):
        return {k: (v if k in ("id", "source") else _fix(v)) for k, v in obj.items()}
    return obj


def leftovers(r: dict) -> list[str]:
    text = json.dumps({k: v for k, v in r.items() if k not in ("id", "source")}, ensure_ascii=False)
    for w in ALLOW:
        text = text.replace(w, "")
    return [b for b in BRANDS if b in text]


def _fix_knowledge(check: bool) -> tuple[int, dict]:
    n, left = 0, {}
    for f in sorted(KNOWLEDGE.glob("*.json")):
        raw = f.read_text(encoding="utf-8")
        obj = json.loads(raw)
        new = _fix(obj)
        if new != obj:
            n += 1
            if not check:
                f.write_text(json.dumps(new, ensure_ascii=False, indent=2) + ("\n" if raw.endswith("\n") else ""),
                             encoding="utf-8")
        if leftovers(new):
            left[f.stem] = leftovers(new)
    raw = SUBSTITUTIONS.read_text(encoding="utf-8")
    new_raw = raw
    for old, new in SUBSTITUTION_REPLACE:
        new_raw = new_raw.replace(old, new)
    if new_raw != raw:
        n += 1
        if not check:
            SUBSTITUTIONS.write_text(new_raw, encoding="utf-8")
    return n, left


def main(check: bool) -> int:
    changed, left = [], {}
    for f in sorted(RECIPES.glob("recipe_*.json")):
        raw = f.read_text(encoding="utf-8")
        r = json.loads(raw)
        new = _fix(r)
        if new != r:
            changed.append(new)
            if not check:
                f.write_text(json.dumps(new, ensure_ascii=False, indent=2), encoding="utf-8")
        if leftovers(new):
            left[new["id"]] = leftovers(new)
    print(f"{'需要修改' if check else '已修改'} {len(changed)} 道菜谱")
    kn, kleft = _fix_knowledge(check)
    print(f"{'需要修改' if check else '已修改'} {kn} 份厨艺知识／代换字典")
    left.update(kleft)
    if left:
        print("残留：", left)
    if not check and changed:
        from app.core.auth import _connect, _lock, init_db
        from app.recommend import recipes
        init_db()
        with _lock, _connect() as conn:
            conn.executemany("DELETE FROM recipes WHERE id = ?", [(r["id"],) for r in changed])
        recipes._migrate_to_db()   # 从 JSON 重新灌入被删掉的那几道
        recipes.refresh_cache()
        print("资料库 recipes 表已同步")
    return 1 if (check and (changed or kn or left)) else 0


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
