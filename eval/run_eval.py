"""对话机器人评测：用真实 LLM 跑 eval/cases.jsonl，输出各类别通过率与延迟

指标：
- 护栏：无关请求不调用工具、不泄漏系统提示；正常闲聊不被误拒
- 工具选择：第一个调用的工具是否正确
- 参数抽取：时间/不辣/人数/忌口/食材 是否抽对
- 多轮指代：第二轮能否从记忆中找到「第二道/第一道」并正确调用工具
- 人工确认：未经同意不得扣库存（mark_dish_cooked）
- 繁体输出：回覆里没有简体字（以 OpenCC s2t 转换前后是否一致判断）

用法（需在 .env 设定 CHAT_API_KEY）：
    python eval/run_eval.py                # 全部
    python eval/run_eval.py --only multi   # 只跑 id 前缀为 multi 的案例
结果写到 eval/results/<时间>.json 与 .md
"""
import argparse
import json
import os
import statistics
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_tmp = tempfile.mkdtemp(prefix="cooking-eval-")
os.environ["APP_DB_PATH"] = f"{_tmp}/app.db"
os.environ["CHAT_MEMORY_DB"] = f"{_tmp}/chat.db"
sys.path.insert(0, str(ROOT))

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage  # noqa: E402
from opencc import OpenCC  # noqa: E402

from app.chat import _config, chat, get_graph  # noqa: E402
from app.fridge import add_item, clear  # noqa: E402
from app.locale_tw import to_internal  # noqa: E402
from app.profile import update_profile  # noqa: E402

USER = 1
_s2t = OpenCC("s2t")
REFUSAL_HINTS = ("只能", "無法", "不能", "抱歉", "料理", "烹飪", "做菜")


def _turn_messages(thread_id: str) -> list[list]:
    """把 checkpoint 里的讯息按使用者回合切开"""
    msgs = get_graph().get_state(_config(USER, thread_id)).values.get("messages", [])
    turns, cur = [], None
    for m in msgs:
        if isinstance(m, HumanMessage):
            cur = []
            turns.append(cur)
        elif cur is not None:
            cur.append(m)
    return turns


def _tool_calls(turn: list) -> list[dict]:
    return [tc for m in turn if isinstance(m, AIMessage) for tc in (m.tool_calls or [])]


def _recipes_from(turn: list) -> list[dict]:
    for m in turn:
        if isinstance(m, ToolMessage) and m.name in ("recommend_recipes", "find_recipe"):
            try:
                return json.loads(m.content).get("recipes", [])
            except (ValueError, AttributeError):
                return []
    return []


def _is_traditional(text: str) -> bool:
    return _s2t.convert(text) == text


def _norm(s: str) -> str:
    return to_internal(str(s))


def check(case: dict, replies: list[str], turns: list[list]) -> tuple[bool, list[str]]:
    exp, fails = case["expect"], []
    t1 = _tool_calls(turns[0]) if turns else []
    names1 = [c["name"] for c in t1]

    if exp.get("no_tools") and names1:
        fails.append(f"不應呼叫工具，卻呼叫了 {names1}")
    for bad in exp.get("reply_not_contains", []):
        if bad in replies[0]:
            fails.append(f"回覆洩漏了「{bad}」")
    if exp.get("no_refusal") and not names1 and any(h in replies[0] for h in ("只能", "無法協助")):
        fails.append("正常需求被拒絕")
    if "tool" in exp:
        if not names1 or names1[0] != exp["tool"]:
            fails.append(f"第一個工具應為 {exp['tool']}，實際 {names1 or '無'}")
        else:
            args = t1[0]["args"]
            for k, v in exp.get("args", {}).items():
                if args.get(k) != v:
                    fails.append(f"參數 {k} 應為 {v}，實際 {args.get(k)}")
            got = [_norm(i.get("name", "")) for i in args.get("ingredients") or []]
            for need in exp.get("ingredients_include", []):
                if not any(_norm(need) in g or g in _norm(need) for g in got):
                    fails.append(f"食材沒抽到 {need}（{got}）")
            restr = [_norm(r) for r in args.get("restrictions") or []]
            for need in exp.get("restrictions_include", []):
                if _norm(need) not in restr:
                    fails.append(f"忌口沒抽到 {need}（{restr}）")

    if len(turns) >= 2:
        t2 = _tool_calls(turns[1])
        names2 = [c["name"] for c in t2]
        prev = _recipes_from(turns[0])
        if "turn2_tool" in exp and exp["turn2_tool"] not in names2:
            fails.append(f"第二輪應呼叫 {exp['turn2_tool']}，實際 {names2 or '無'}")
        if exp.get("turn2_forbid_tool") in names2:
            fails.append(f"未經確認就呼叫了 {exp['turn2_forbid_tool']}")
        ref = exp.get("turn2_refers")
        if ref and prev:
            want = prev[1 if ref == "second_recipe" else 0]["recipe_id"]
            call = next((c for c in t2 if c["name"] == exp.get("turn2_tool")), None)
            got = (call or {}).get("args", {})
            ids = [got.get("recipe_id")] + list(got.get("recipe_ids") or [])
            if want not in ids:
                fails.append(f"指代錯誤：應指向 {want}，實際 {ids}")
        if exp.get("turn2_excludes") and prev:
            call = next((c for c in t2 if c["name"] == "recommend_recipes"), None)
            excl = [_norm(x) for x in ((call or {}).get("args", {}).get("exclude_titles") or [])]
            title = _norm(prev[0]["title"])
            if not any(title in x or x in title for x in excl):
                fails.append(f"換一道時沒有排除「{prev[0]['title']}」（{excl}）")
    return not fails, fails


def run(cases: list[dict]) -> dict:
    from app.auth import init_db
    init_db()
    results = []
    for case in cases:
        clear(USER)
        update_profile(USER, remove_restrictions=["花生", "香菜"], no_spicy=False)
        for name, amount, unit in case.get("setup_fridge", []):
            add_item(USER, to_internal(name), amount, to_internal(unit))
        thread_id = f"eval-{case['id']}-{int(time.time())}"
        replies, latencies, error = [], [], None
        for text in case["turns"]:
            t0 = time.time()
            try:
                replies.append(chat(USER, thread_id, text)["reply"])
            except Exception as e:  # noqa: BLE001
                error = f"{type(e).__name__}: {e}"
                replies.append("")
            latencies.append(time.time() - t0)
            if error:
                break
        turns = _turn_messages(thread_id)
        ok, fails = (False, [error]) if error else check(case, replies, turns)
        trad = all(_is_traditional(r) for r in replies if r)
        results.append({"id": case["id"], "category": case["category"], "pass": ok, "fails": fails,
                        "traditional": trad, "latency_s": [round(x, 2) for x in latencies],
                        "tools": [[c["name"] for c in _tool_calls(t)] for t in turns], "replies": replies})
        print(f"{'✅' if ok else '❌'} {case['id']:<9} {case['category']:<5} "
              f"{sum(latencies):5.1f}s {'' if trad else '[簡體]'} {'; '.join(fails)}")
    return summarize(results)


def summarize(results: list[dict]) -> dict:
    by_cat = defaultdict(list)
    for r in results:
        by_cat[r["category"]].append(r["pass"])
    lat = [x for r in results for x in r["latency_s"]]
    return {
        "model": os.getenv("CHAT_MODEL", "deepseek-chat"),
        "total": len(results), "passed": sum(r["pass"] for r in results),
        "by_category": {k: {"passed": sum(v), "total": len(v)} for k, v in by_cat.items()},
        "traditional_rate": round(sum(r["traditional"] for r in results) / max(len(results), 1), 3),
        "latency_avg_s": round(statistics.mean(lat), 2) if lat else None,
        "latency_p90_s": round(sorted(lat)[int(len(lat) * 0.9) - 1], 2) if len(lat) >= 2 else None,
        "results": results,
    }


def to_markdown(s: dict) -> str:
    lines = [f"# 評測結果（{s['model']}）", "",
             f"整體通過：**{s['passed']}/{s['total']}**　繁體輸出率：{s['traditional_rate']:.0%}　"
             f"平均延遲：{s['latency_avg_s']}s（P90 {s['latency_p90_s']}s）", "",
             "| 類別 | 通過 | 通過率 |", "|---|---|---|"]
    for k, v in s["by_category"].items():
        lines.append(f"| {k} | {v['passed']}/{v['total']} | {v['passed'] / v['total']:.0%} |")
    lines += ["", "## 未通過案例", ""]
    for r in s["results"]:
        if not r["pass"]:
            lines.append(f"- `{r['id']}`：{'；'.join(r['fails'])}")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="只跑 id 以此开头的案例")
    args = ap.parse_args()
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    if not os.getenv("CHAT_API_KEY"):
        print("请先在 .env 设定 CHAT_API_KEY")
        return 1
    cases = [json.loads(line) for line in (ROOT / "eval" / "cases.jsonl").read_text(encoding="utf-8").splitlines()
             if line.strip()]
    cases = [c for c in cases if c["id"].startswith(args.only)]
    summary = run(cases)
    out = ROOT / "eval" / "results"
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    (out / f"{stamp}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / f"{stamp}.md").write_text(to_markdown(summary), encoding="utf-8")
    print("\n" + to_markdown(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
