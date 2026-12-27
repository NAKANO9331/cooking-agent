"""OCR 文本 → 结构化菜谱（DeepSeek 批量转换）

流程：
1. 读 ocr_<书>.txt（按页标记）
2. 切分成菜谱块（按菜名标题行）
3. 每批 8 道菜交给 LLM 转成菜谱 JSON（量化所有食材）
4. 营养自动计算（nutrition.estimate）+ 校验（无模糊量词）
5. 输出 data/recipes/recipe_XXX.json（verified=False，source=原书名）

用法：python scripts/data/structurize.py <ocr文件> [--start N] [--limit M]
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from single_instance import acquire, release

if not acquire("structurize"):
    sys.exit(0)

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from app.recommend.nutrition import estimate
from app.recommend.recipes import load_recipes

OUT_DIR = ROOT / "data" / "recipes"
KNOWLEDGE_DIR = ROOT / "data" / "kitchen_knowledge"
BATCH_SIZE = 2

STRUCT_PROMPT = """你是菜谱结构化专家。把【菜谱文本】转成严格 JSON，每段内容一个对象，只输出 JSON 数组。

【输出 Schema】
[{
  "type": "recipe",   // 菜谱 或 "knowledge"（刀工/预处理/技巧/食材知识等非完整菜谱）
  "title": "菜名或技巧名",
  "cuisine": "菜系（家常菜/川菜/粤菜/凉菜/主食等）",
  "description": "一句话特色",
  "prep_time_minutes": 备菜分钟,
  "cook_time_minutes": 烹饪分钟,
  "difficulty": "简单/中等/困难",
  "servings": 2,
  "appliances_needed": ["炒锅", "燃气灶"],
  "ingredients": [{"name": "食材", "amount": "200", "unit": "g"}],
  "seasonings": [{"name": "调料", "amount": "3", "unit": "g"}],
  "steps": [{"title": "步骤名", "instruction": "具体做法（含量化）", "timer_seconds": 0, "tip": "小提示"}]
}]

【铁律】
1. 完整菜谱（有主料+调料+烹饪步骤）→ type="recipe"，所有食材/调料必须量化（克/毫升/个/勺），文本里的"适量/少许"转成合理数值
2. 不是完整菜谱的内容（刀工切法/食材预处理/烹饪技巧/食材百科/制作关键/菜系介绍）→ type="knowledge"，steps 放操作说明，ingredients 可为空
3. 步骤要完整可执行；timer_seconds 是烧/煮/焖等需要计时的秒数
4. 只能基于文本内容，缺失信息按常识补全但不要编造
5. 只输出 JSON 数组，不要任何解释文字
6. 【OCR 说明】文本来自扫描书 OCR，可能有多列排版交错/文字顺序错乱/个别错字：a) 尽力识别菜谱内容，以"原料/辅料/制作/步骤"等信息为准拼接；b) 识别不出完整菜谱但有关键做法 → type="knowledge"；c) 无法理解的杂讯 → 跳过，不要编造
7. 如果整段文本完全没有烹饪内容，输出空数组 []"""


def read_ocr(path: Path) -> str:
    return path.read_text(encoding="utf-8")


RECIPE_MARKERS = ("原料", "主料", "辅料", "配料", "调料")
STEP_RE = re.compile(r"[1１]\s*[、.]|第[一二三四五]步|步骤[一二三四五]")


def _looks_like_recipe_page(p: str) -> bool:
    """菜谱页判定：含 原料/主料/辅料 标记 且 含步骤编号（1、/1.）"""
    has_ing = any(m in p for m in RECIPE_MARKERS)
    has_step = bool(STEP_RE.search(p))
    return has_ing and has_step


def split_blocks(text: str) -> list[str]:
    """按页标记切分；只保留菜谱页（原料标记 + 步骤编号双条件）

    OCR 扫描书多列排版，食材百科/文化介绍页也常含"原料/制作"字样，
    必须叠加步骤编号条件过滤，避免 LLM 空转。
    """
    pages = re.split(r"<!-- 第\d+页 -->", text)
    kept = []
    for pg in pages:
        pg = pg.strip()
        if len(pg) > 20 and _looks_like_recipe_page(pg):
            kept.append(pg)
    return kept


def get_llm():
    from langchain_openai import ChatOpenAI
    import os
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    return ChatOpenAI(
        model=os.getenv("CHAT_MODEL", "deepseek-chat"),
        api_key=os.getenv("CHAT_API_KEY", ""),
        base_url=os.getenv("CHAT_BASE_URL", "https://api.deepseek.com/v1"),
        temperature=0.2,
        max_tokens=8000,
        timeout=120,
    )


def extract_json(text: str):
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
    start, end = text.find("["), text.rfind("]")
    if start != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            return None
    return None


def build_recipe(rec: dict, source: str, idx: int) -> dict:
    """把 LLM 输出转成标准 recipe JSON（营养自动算）"""
    # 营养估算（食材+调料）
    items = [{"name": i["name"], "amount": i["amount"], "unit": i.get("unit", "g")}
             for i in rec.get("ingredients", [])]
    items += [{"name": s["name"], "amount": s["amount"], "unit": s.get("unit", "g")}
              for s in rec.get("seasonings", [])]
    est = estimate(items)
    servings = max(rec.get("servings", 2), 1)
    return {
        "id": f"recipe_{idx:03d}",
        "title": rec["title"],
        "description": rec.get("description", ""),
        "cuisine": rec.get("cuisine", "家常菜"),
        "prep_time_minutes": int(rec.get("prep_time_minutes", 5)),
        "cook_time_minutes": int(rec.get("cook_time_minutes", 10)),
        "difficulty": rec.get("difficulty", "简单"),
        "calories_kcal": est["kcal"],
        "appliances_needed": rec.get("appliances_needed", ["炒锅", "燃气灶"]),
        "servings": servings,
        "ingredients": [{"name": i["name"], "amount": str(i["amount"]), "unit": i.get("unit", "g"),
                         "category": "其他"} for i in rec.get("ingredients", [])],
        "seasonings": [{"name": s["name"], "amount": str(s["amount"]), "unit": s.get("unit", "g"),
                        "optional": bool(s.get("optional", False))} for s in rec.get("seasonings", [])],
        "steps": [{"step_number": i + 1, "title": s.get("title", f"步骤{i + 1}"),
                   "instruction": s.get("instruction", ""),
                   "timer_seconds": int(s.get("timer_seconds", 0)), "tip": s.get("tip", "")}
                  for i, s in enumerate(rec.get("steps", []))],
        "nutrition_highlights": {
            "protein_g": round(est["protein_g"] / servings, 1),
            "carbs_g": round(est["carbs_g"] / servings, 1),
            "fat_g": round(est["fat_g"] / servings, 1),
        },
        "substitutions": [],
        "tags": [rec.get("cuisine", "家常菜"), "原书"],
        "source": source,
        "verified": False,
        "_unknown": est["unknown"],
    }


def _safe_name(title: str) -> str:
    """文件名安全化：去掉 Windows 非法字符"""
    return re.sub(r'[\\/:*?"<>|]', "_", title)[:60]


def validate(recipe: dict) -> list[str]:
    """菜谱校验（knowledge 类型不校验菜谱规则）"""
    errors = []
    if recipe.get("type") == "knowledge":
        return errors
    # 模糊量词只查食材/调料字段（步骤描述里的"适量"不算）
    fuzzy = ["少许", "适量", "若干", "一点", "少量", "酌情"]
    for grp in ("ingredients", "seasonings"):
        for it in recipe.get(grp, []):
            if any(w in str(it.get("amount", "")) for w in fuzzy):
                errors.append(f"{grp}含模糊量词")
                break
    if not recipe["ingredients"]:
        errors.append("无食材")
    if len(recipe["steps"]) < 2:
        errors.append("步骤不足")
    return errors


def main():
    if len(sys.argv) < 2:
        print("用法: python scripts/data/structurize.py <ocr文件> [--start N] [--limit-batches M] [--workers N]")
        sys.exit(1)
    ocr_file = Path(sys.argv[1])
    start = 0
    limit_batches = None
    workers = 1
    if "--start" in sys.argv:
        start = int(sys.argv[sys.argv.index("--start") + 1])
    if "--limit-batches" in sys.argv:
        limit_batches = int(sys.argv[sys.argv.index("--limit-batches") + 1])
    if "--workers" in sys.argv:
        workers = int(sys.argv[sys.argv.index("--workers") + 1])
    if "--workers" not in sys.argv and os.environ.get("STRUCTURIZE_WORKERS"):
        workers = int(os.environ.get("STRUCTURIZE_WORKERS"))

    src_path = ROOT / "data" / "source_extracted" / ocr_file
    if not src_path.exists():
        print(f"文件不存在: {src_path}")
        sys.exit(1)

    blocks = split_blocks(read_ocr(src_path))
    blocks = blocks[start:]
    if limit_batches:
        blocks = blocks[:limit_batches * BATCH_SIZE]
    print(f"共 {len(blocks)} 个文本块（从第 {start} 块开始，限 {limit_batches or '全部'} 批）")

    llm = get_llm()
    existing = load_recipes()
    existing_titles = {r["title"] for r in existing}
    next_idx = max((int(r["id"].split("_")[1]) for r in existing), default=0) + 1

    ok, skipped, errors = 0, 0, 0
    k_ok = 0
    KNOWLEDGE_DIR.mkdir(parents=True, exist_ok=True)
    k_existing = {f.stem for f in KNOWLEDGE_DIR.glob("*.json")}
    # 并发 LLM 调用：线程池提交全部批次，主线程按顺序取结果写盘（ID 连续性）
    from concurrent.futures import ThreadPoolExecutor

    def _make_llm():
        from langchain_openai import ChatOpenAI
        import os as _os
        from dotenv import load_dotenv as _load
        _load(ROOT / ".env")
        return ChatOpenAI(
            model=_os.getenv("CHAT_MODEL", "deepseek-chat"),
            api_key=_os.getenv("CHAT_API_KEY", ""),
            base_url=_os.getenv("CHAT_BASE_URL", "https://api.deepseek.com/v1"),
            temperature=0.2,
            max_tokens=8000,
            timeout=180,
        )

    def _call(batch_text: str):
        """LLM 调用 + 失败重试（每线程独立实例，避免并发共享问题）"""
        llm_local = _make_llm()
        human = f"【菜谱文本】\n{batch_text}"
        for attempt in range(2):
            try:
                resp = llm.invoke([("system", STRUCT_PROMPT), ("human", human)])
                content = resp.content if hasattr(resp, "content") else str(resp)
                parsed = extract_json(content)
                if parsed is not None:
                    return parsed
                if attempt == 0:
                    # 重试：强调只输出 JSON 数组
                    human = f"【菜谱文本】\n{batch_text}\n\n【再次提醒】只输出 JSON 数组，不要任何解释；没有内容就输出 []"
            except Exception:
                if attempt == 1:
                    raise
        return None

    batch_indexes = list(range(0, len(blocks), BATCH_SIZE))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {bi: pool.submit(_call, "\n\n---\n\n".join(blocks[bi:bi + BATCH_SIZE])) for bi in batch_indexes}
        for bi in batch_indexes:
            batch = blocks[bi:bi + BATCH_SIZE]
            try:
                parsed = futures[bi].result(timeout=600)
            except Exception as e:
                print(f"  ⚠️ 批次{bi // BATCH_SIZE} LLM 失败: {e}")
                errors += len(batch)
                continue
            if not parsed:
                print(f"  ⚠️ 批次{bi // BATCH_SIZE} JSON 解析失败")
                errors += len(batch)
                continue
            for rec in parsed:
                try:
                    # 知识分流：刀工/技巧/预处理 → kitchen_knowledge
                    if rec.get("type") == "knowledge":
                        k_title = _safe_name(rec.get("title", ""))
                        k_file = KNOWLEDGE_DIR / f"{k_title}.json"
                        if k_file.exists():
                            skipped += 1
                            continue
                        k_file.write_text(json.dumps({
                            "title": rec.get("title", ""),
                            "category": "刀工/技巧" if any(k in rec.get("title", "") for k in ["切", "刀", "处理", "法"]) else "厨艺知识",
                            "content": "\n".join(s.get("instruction", "") for s in rec.get("steps", [])),
                            "source": src_path.stem,
                        }, ensure_ascii=False, indent=2), encoding="utf-8")
                        k_ok += 1
                        continue
                    if rec["title"] in existing_titles:
                        skipped += 1
                        continue
                    recipe = build_recipe(rec, src_path.stem, next_idx)
                    # 营养未知不跳过：保留 _unknown 标记，用已知食材算热量（调料类未知影响小）
                    errs = validate(recipe)
                    if errs:
                        skipped += 1
                        print(f"  ⏭️ {recipe['title']}: {'; '.join(errs)}")
                        continue
                    (OUT_DIR / f"{recipe['id']}.json").write_text(
                        json.dumps(recipe, ensure_ascii=False, indent=2), encoding="utf-8")
                    existing_titles.add(recipe["title"])
                    next_idx += 1
                    ok += 1
                except Exception as e:
                    errors += 1
                    print(f"  ❌ 单菜失败: {e}")
            print(f"  批次 {bi // BATCH_SIZE + 1} 完成（累计成功 {ok}）")

    print(f"\n完成: 菜谱成功 {ok} | 知识 {k_ok} | 跳过 {skipped} | 错误 {errors}")
    print(f"菜谱库现有 {len(load_recipes())} 道 → 新文件写入 data/recipes/")
    print(f"厨艺知识 {k_ok} 条 → data/kitchen_knowledge/")
    release("structurize")


if __name__ == "__main__":
    main()
