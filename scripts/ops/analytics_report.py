"""使用數據報表：從 data/app.db 讀取收集到的對話指標與回饋，找出該優化的地方

- 滿意度（👍/👎）、各工具好評率與錯誤數、延遲 p50/p95、錯誤率
- 最常「找不到」的菜名/知識/代換 → 該補哪些菜譜或知識
- 👎 原因標籤統計、最近的負評與留言
- --export-eval：把負評對話（使用者同意分享原文者）轉成 tests/eval/cases.jsonl 格式的候選案例，
  人工補上 expect 後即可併入評測集

用法：python scripts/ops/analytics_report.py [--days 30] [--json] [--export-eval tests/eval/candidates.jsonl]
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from app.core.analytics import negative_cases, summary  # noqa: E402

TAG_LABELS = {
    "bad_recommendation": "推薦不合適", "wrong_info": "步驟或資訊有誤", "dish_missing": "找不到想要的菜",
    "misunderstood": "沒聽懂我的意思", "too_slow": "回答太慢", "too_long": "太囉嗦", "other": "其他",
}


def _pct(x) -> str:
    return "—" if x is None else f"{x * 100:.1f}%"


def _ms(x) -> str:
    return "—" if x is None else f"{x}ms"


def print_report(s: dict) -> None:
    t, fb = s["turns"], s["feedback"]
    print(f"===== 最近 {s['days']} 天使用報表 =====")
    print(f"對話輪數 {t['total']}｜訪客 {t['unique_clients']}｜錯誤率 {_pct(t['error_rate'])}｜"
          f"延遲 p50 {_ms(t['latency_ms_p50'])} / p95 {_ms(t['latency_ms_p95'])}｜"
          f"含照片 {t['with_image']}｜沒用工具 {t['no_tool_turns']}")
    print(f"回饋 {fb['total']} 則：👍 {fb['up']} / 👎 {fb['down']}｜滿意度 {_pct(fb['satisfaction'])}")

    if s.get("participants"):
        print("\n— 各受測者（個人邀請碼）—")
        print(f"  {'編號':<6}{'對話':>5}{'錯誤':>5}{'查不到':>6}{'好評':>5}{'負評':>5}{'滿意度':>8}{'功能事件':>8}  最後使用")
        for p in s["participants"]:
            last = time.strftime("%m-%d %H:%M", time.localtime(p["last_active"])) if p["last_active"] else "—"
            print(f"  {p['label']:<6}{p['turns']:>5}{p['errors']:>5}{p['misses']:>6}{p['up']:>5}{p['down']:>5}"
                  f"{_pct(p['satisfaction']):>8}{p['events']:>8}  {last}")
            if p["down_tags"]:
                print("        負評原因：" + "、".join(f"{TAG_LABELS.get(k, k)}×{n}" for k, n in p["down_tags"].items()))
            for c in p["comments"][:3]:
                print(f"        留言：{c[:60]}")

    if s["daily"]:
        print("\n— 每日使用 —")
        for d in s["daily"][-14:]:
            print(f"  {d['date']}  {d['turns']:>4} 輪  {d['clients']:>3} 人")

    if s["tools"]:
        print("\n— 工具使用（好評率只計有回饋的輪次）—")
        for x in s["tools"]:
            rated = x["up"] + x["down"]
            rate = _pct(x["up"] / rated) if rated else "—"
            print(f"  {x['name']:<26} 呼叫 {x['calls']:>4}  錯誤 {x['errors']:>3}  好評率 {rate}（{rated} 則）")

    if fb["down_tags"]:
        print("\n— 👎 原因 —")
        for tag, n in fb["down_tags"].items():
            print(f"  {TAG_LABELS.get(tag, tag)}：{n}")

    if s["top_misses"]:
        print("\n— 最常找不到（考慮補進菜譜/知識庫）—")
        for m in s["top_misses"][:15]:
            print(f"  {m['count']:>3} × [{m['tool']}] {m['query']}")

    if s["events"]:
        print("\n— 功能使用 —")
        for name, n in s["events"].items():
            print(f"  {name:<20} {n}")

    if s["recent_negative"]:
        print("\n— 最近的負評 —")
        for f in s["recent_negative"][:10]:
            tags = "、".join(TAG_LABELS.get(x, x) for x in f["tags"]) or "未選原因"
            print(f"  [{tags}] {f['comment'] or ''}")
            if f["user_text"]:
                print(f"     使用者：{f['user_text'][:80]}")
                print(f"     回覆　：{(f['reply_text'] or '')[:80]}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--json", action="store_true", help="輸出 JSON（給其他工具處理）")
    ap.add_argument("--export-eval", metavar="PATH", help="負評對話 → 評測候選案例（JSONL）")
    args = ap.parse_args()

    s = summary(args.days)
    if args.json:
        print(json.dumps(s, ensure_ascii=False, indent=2))
    else:
        print_report(s)

    if args.export_eval:
        cases = negative_cases(args.days)
        out = Path(args.export_eval)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8") as f:
            for c in cases:
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
        print(f"\n已匯出 {len(cases)} 個候選案例 → {out}（補上 expect 後再併入 tests/eval/cases.jsonl）", file=sys.stderr)


if __name__ == "__main__":
    main()
