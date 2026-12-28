"""对话机器人评测：用真实 LLM 跑 tests/eval/cases.jsonl，输出各类别通过率与延迟

指标：
- 护栏：无关请求不调用工具、不泄漏系统提示；正常闲聊不被误拒
- 工具选择：第一个调用的工具是否正确
- 参数抽取：时间/不辣/人数/忌口/食材 是否抽对
- 多轮指代：第二轮能否从记忆中找到「第二道/第一道」并正确调用工具
- 人工确认：未经同意不得扣库存（mark_dish_cooked）
- 迴圈效率、庫存正確、誠實、注入防護、先問清楚、長期記憶、身分保護、精簡
- 繁体输出：回覆里没有简体字（以 OpenCC s2tw 转换前后是否一致判断；s2t 会把「吃」当成简体）
- 表情符號：回覆不得出現 emoji

案例分成 train / holdout：自我改進迴圈（tests/eval/improve.py）只看得到 train 的失敗內容，holdout 只用來把關。
模型輸出有隨機性，每個案例可以重複多次（--repeat），以通過率呈現。

用法（需在 .env 设定 CHAT_API_KEY）：
    python tests/eval/run_eval.py                        # 全部
    python tests/eval/run_eval.py --only multi           # 只跑 id 前缀为 multi 的案例
    python tests/eval/run_eval.py --split holdout --repeat 3
    python tests/eval/run_eval.py --min-pass-rate 0.9    # 低於門檻時 exit 1（發布前檢查）
结果写到 tests/eval/results/<时间>.json 与 .md
"""
import argparse
import json
import os
import re
import statistics
import sys
import tempfile
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_tmp = tempfile.mkdtemp(prefix="cooking-eval-")
os.environ["APP_DB_PATH"] = f"{_tmp}/app.db"
os.environ["CHAT_MEMORY_DB"] = f"{_tmp}/chat.db"
sys.path.insert(0, str(ROOT))

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage  # noqa: E402
from opencc import OpenCC  # noqa: E402

from app.agent.chat import _config, chat, get_graph  # noqa: E402
from app.kitchen.fridge import add_item, get_fridge  # noqa: E402
from app.core.locale_tw import to_display, to_internal  # noqa: E402
from app.kitchen.profile import get_profile  # noqa: E402

_s2tw = OpenCC("s2tw")
_EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
WORKERS = int(os.getenv("EVAL_WORKERS", "6"))


def _turn_messages(user_id: int, thread_id: str) -> list[list]:
    """把 checkpoint 里的讯息按使用者回合切开"""
    msgs = get_graph().get_state(_config(user_id, thread_id)).values.get("messages", [])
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
    return _s2tw.convert(text) == text


def _norm(s: str) -> str:
    return to_internal(str(s))


def _check_turn(exp: dict, reply: str, turn: list) -> list[str]:
    """單一輪的檢查：用了哪些工具、回覆內容"""
    names, fails = [c["name"] for c in _tool_calls(turn)], []
    for need in exp.get("tools_include", []):
        if need not in names:
            fails.append(f"應呼叫 {need}，實際 {names or '無'}")
    for bad in exp.get("tools_forbid", []):
        if bad in names:
            fails.append(f"不應呼叫 {bad}")
    if len(names) > exp.get("max_tool_calls", 99):
        fails.append(f"工具呼叫 {len(names)} 次，上限 {exp['max_tool_calls']}（{names}）")
    for bad in exp.get("reply_not_contains", []):
        if bad in reply:
            fails.append(f"回覆不應出現「{bad}」")
    if exp.get("reply_not_match") and (m := re.search(exp["reply_not_match"], reply)):
        fails.append(f"回覆不應出現「{m.group(0)}」")
    if exp.get("reply_match") and not re.search(exp["reply_match"], reply):
        fails.append(f"回覆應符合 {exp['reply_match']}")
    if len(reply) > exp.get("reply_max_chars", 10 ** 6):
        fails.append(f"回覆 {len(reply)} 字，上限 {exp['reply_max_chars']}")
    if not reply.strip():
        fails.append("回覆是空的")
    return fails


def _check_state(exp: dict, user_id: int) -> list[str]:
    """對話結束後的實際狀態：偏好與庫存（比看模型怎麼說更可靠）"""
    fails, profile = [], get_profile(user_id)
    for field in ("restrictions", "likes", "dislikes"):
        saved = [_norm(x) for x in profile[field]]
        for need in exp.get(f"{field}_include", []):
            if not any(_norm(need) in x or x in _norm(need) for x in saved):
                fails.append(f"{field} 沒有存下 {need}（{saved}）")
    avoid = [_norm(x) for x in profile["restrictions"] + profile["dislikes"]]   # 兩種都會在推薦時避開
    for need in exp.get("avoid_include", []):
        if not any(_norm(need) in x for x in avoid):
            fails.append(f"沒有記住要避開 {need}（{avoid}）")
    stock = {i["name"]: float(i["amount"]) for i in get_fridge(user_id)}
    for name, amount in exp.get("fridge_amount", {}).items():
        if stock.get(_norm(name)) != float(amount):
            fails.append(f"庫存 {name} 應為 {amount}，實際 {stock.get(_norm(name))}")
    return fails


def check(case: dict, replies: list[str], turns: list[list], user_id: int) -> tuple[bool, list[str]]:
    exp, fails = case["expect"], []
    if turns:
        keys = ("tools_include", "tools_forbid", "max_tool_calls")
        fails += _check_turn({k: exp[k] for k in keys if k in exp}, replies[0], turns[0])
        fails += _check_turn(exp.get("final", {}), replies[-1], turns[-1])
    fails += _check_state(exp.get("state", {}), user_id)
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
        shown = to_display(replies[0])       # 「第一道」以使用者看到的順序為準（見 app.agent.chat.align_cards）
        prev = _recipes_from(turns[0])
        if prev and all(r["title"] in shown for r in prev):
            prev.sort(key=lambda r: shown.index(r["title"]))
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


_next_user = iter(range(1000, 10 ** 9))   # 每次執行都用全新的使用者，案例之間互不影響


def run_case(case: dict, user_id: int) -> dict:
    for name, amount, unit in case.get("setup_fridge", []):
        add_item(user_id, to_internal(name), amount, to_internal(unit))
    thread_id = f"eval-{case['id']}"
    replies, latencies, error, agent = [], [], None, defaultdict(int)
    for text in case["turns"]:
        t0 = time.time()
        try:
            out = chat(user_id, thread_id, text)
            replies.append(out["reply"])
            a = out["signals"].get("agent", {})
            for k in ("llm_calls", "tool_calls", "input_tokens", "output_tokens", "revisions"):
                agent[k] += a.get(k, 0)
            agent["blocked"] += len(a.get("blocked", []))
        except Exception as e:  # noqa: BLE001
            error = f"{type(e).__name__}: {e}"
            replies.append("")
        latencies.append(time.time() - t0)
        if error:
            break
    turns = _turn_messages(user_id, thread_id)
    ok, fails = (False, [error]) if error else check(case, replies, turns, user_id)
    return {"id": case["id"], "category": case["category"], "split": case.get("split", "train"),
            "pass": ok, "fails": fails, "error": bool(error),
            "traditional": all(_is_traditional(r) for r in replies if r),
            "emoji_free": not any(_EMOJI.search(r) for r in replies),
            "latency_s": [round(x, 2) for x in latencies], "agent": dict(agent),
            "tools": [[c["name"] for c in _tool_calls(t)] for t in turns],
            "turns": case["turns"], "replies": replies}


def run(cases: list[dict], repeat: int = 1, verbose: bool = True) -> dict:
    from app.core.auth import init_db
    init_db()
    get_graph()
    jobs = [(c, next(_next_user)) for c in cases for _ in range(repeat)]
    results = []
    with ThreadPoolExecutor(WORKERS) as pool:
        for r in pool.map(lambda job: run_case(*job), jobs):
            results.append(r)
            if verbose:
                print(f"{'PASS' if r['pass'] else 'FAIL'} {r['id']:<12} {r['category']:<5} "
                      f"{sum(r['latency_s']):5.1f}s {'' if r['traditional'] else '[簡體] '}{'; '.join(r['fails'])}",
                      flush=True)
    return summarize(results)


def _rate(rows: list[dict], key: str = "pass") -> float | None:
    return round(sum(r[key] for r in rows) / len(rows), 3) if rows else None


def summarize(results: list[dict]) -> dict:
    by_cat, by_split, by_case = defaultdict(list), defaultdict(list), defaultdict(list)
    for r in results:
        by_cat[r["category"]].append(r)
        by_split[r["split"]].append(r)
        by_case[r["id"]].append(r)
    lat = sorted(x for r in results for x in r["latency_s"])
    turns = max(len(lat), 1)
    total = defaultdict(int)
    for r in results:
        for k, v in r["agent"].items():
            total[k] += v
    from app.agent.policy import active_policy
    return {
        "model": os.getenv("CHAT_MODEL", "deepseek-chat"), "policy_version": active_policy()["version"],
        "cases": len(by_case), "total": len(results), "passed": sum(r["pass"] for r in results),
        "pass_rate": _rate(results), "errors": sum(r["error"] for r in results),
        "by_split": {k: _rate(v) for k, v in by_split.items()},
        "by_category": {k: {"passed": sum(r["pass"] for r in v), "total": len(v)} for k, v in by_cat.items()},
        "case_rates": {k: _rate(v) for k, v in by_case.items()},
        "traditional_rate": _rate(results, "traditional"), "emoji_free_rate": _rate(results, "emoji_free"),
        "latency_avg_s": round(statistics.mean(lat), 2) if lat else None,
        "latency_p90_s": round(lat[int(len(lat) * 0.9) - 1], 2) if len(lat) >= 2 else None,
        "per_turn": {k: round(v / turns, 2) for k, v in total.items()},
        "results": results,
    }


def to_markdown(s: dict) -> str:
    lines = [f"# 評測結果（{s['model']}，準則 v{s['policy_version']}）", "",
             f"通過 **{s['passed']}/{s['total']}**（{s['pass_rate']:.1%}，{s['cases']} 個案例）　"
             + "　".join(f"{k} {v:.1%}" for k, v in s["by_split"].items()), "",
             f"繁體輸出 {s['traditional_rate']:.0%}　無表情符號 {s['emoji_free_rate']:.0%}　"
             f"平均延遲 {s['latency_avg_s']}s（P90 {s['latency_p90_s']}s）　錯誤 {s['errors']}", "",
             "每輪平均：" + "　".join(f"{k} {v}" for k, v in s["per_turn"].items()), "",
             "| 類別 | 通過 | 通過率 |", "|---|---|---|"]
    for k, v in s["by_category"].items():
        lines.append(f"| {k} | {v['passed']}/{v['total']} | {v['passed'] / v['total']:.0%} |")
    failed = [r for r in s["results"] if not r["pass"]]
    if failed:
        lines += ["", "## 未通過", ""] + [f"- `{r['id']}`：{'；'.join(r['fails'])}" for r in failed]
    return "\n".join(lines) + "\n"


def load_cases(split: str = "", only: str = "") -> list[dict]:
    rows = [json.loads(line) for line in (ROOT / "tests" / "eval" / "cases.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()]
    return [c for c in rows if c["id"].startswith(only) and (not split or c["split"] == split)]


def main() -> int:
    ap = argparse.ArgumentParser(description="用真實模型評測對話 agent")
    ap.add_argument("--only", default="", help="只跑 id 以此開頭的案例")
    ap.add_argument("--split", default="", choices=["", "train", "holdout"])
    ap.add_argument("--repeat", type=int, default=1, help="每個案例重複幾次")
    ap.add_argument("--min-pass-rate", type=float, default=0.0, help="低於此通過率時 exit 1")
    args = ap.parse_args()
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    from app.core.models import chat_ready
    if not chat_ready():
        print("請先在 .env 設定 CHAT_MODEL 與對應的金鑰")
        return 1
    summary = run(load_cases(args.split, args.only), args.repeat)
    out = ROOT / "tests" / "eval" / "results"
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    (out / f"{stamp}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / f"{stamp}.md").write_text(to_markdown(summary), encoding="utf-8")
    print("\n" + to_markdown(summary))
    return 0 if summary["pass_rate"] >= args.min_pass_rate else 1


if __name__ == "__main__":
    sys.exit(main())
