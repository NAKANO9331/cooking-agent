"""使用者測試的個人邀請碼管理

  python scripts/ops/invites.py create 10            # 建立 P01–P10（接在現有編號後面）
  python scripts/ops/invites.py create 5 --prefix T  # 另一組：T01–T05
  python scripts/ops/invites.py list                 # 每個人的碼、狀態、是否用過、對話輪數
  python scripts/ops/invites.py links                # 每個人的專屬連結（用目前分享中的網址）
  python scripts/ops/invites.py revoke P03           # 停用（碼外流、受測者退出）；restore P03 恢復

- 每組碼對應一位受測者的帳號：換手機、換瀏覽器都是同一個帳號，冰箱跟著走；額度也按人計算
- 受測者編號（P01…）只是代號，對應到哪位真人請另外保管，不要寫進系統
- 有任何有效的個人碼時，沒有碼的人會被擋在輸入畫面；.env 的 ACCESS_CODE（共用碼）若有設定仍可使用
- links 也會存一份 CSV 到 data/share-logs/invite-links.csv（已排除在 git 之外），方便逐一發送
"""
import argparse
import csv
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

from app.core import invites  # noqa: E402

SHARE_URL = ROOT / "data" / "share-logs" / "share-url.txt"
CSV_PATH = ROOT / "data" / "share-logs" / "invite-links.csv"


def _base_url(arg: str | None) -> str | None:
    if arg:
        return arg.rstrip("/")
    if SHARE_URL.exists():
        return SHARE_URL.read_text(encoding="utf-8").strip().split("/?")[0].rstrip("/")
    return None


def _when(ts) -> str:
    return time.strftime("%m-%d %H:%M", time.localtime(ts)) if ts else "—"


def cmd_create(a):
    rows = invites.create(a.count, prefix=a.prefix.upper(), note=a.note)
    print(f"已建立 {len(rows)} 組邀請碼：")
    for r in rows:
        print(f"  {r['label']:<6} {r['code']}")
    if _base_url(a.base):
        print()
        cmd_links(a)


def cmd_list(_a):
    rows = invites.list_all()
    if not rows:
        print("還沒有個人邀請碼，先執行：python scripts/ops/invites.py create 10")
        return
    print(f"  {'編號':<6}{'邀請碼':<14}{'狀態':<6}{'第一次使用':<13}{'最後使用':<13}{'對話':>4}  備註")
    for r in rows:
        status = "停用" if r["revoked_at"] else ("使用中" if r["first_used_at"] else "未使用")
        print(f"  {r['label']:<6}{r['code']:<14}{status:<6}{_when(r['first_used_at']):<13}{_when(r['last_used_at']):<13}"
              f"{r['turns']:>4}  {r['note'] or ''}")


def cmd_links(a):
    base = _base_url(a.base)
    if not base:
        print("找不到目前的分享網址：先執行 bash scripts/ops/share.sh，或用 --base https://… 指定")
        return
    rows = [r for r in invites.list_all() if not r["revoked_at"]]
    if not rows:
        print("沒有有效的個人邀請碼")
        return
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with CSV_PATH.open("w", encoding="utf-8-sig", newline="") as f:   # utf-8-sig：Excel 開啟不會亂碼
        w = csv.writer(f)
        w.writerow(["受測者編號", "邀請碼", "專屬連結", "備註"])
        for r in rows:
            w.writerow([r["label"], r["code"], f"{base}/?code={r['code']}", r["note"] or ""])
    print(f"每位受測者的專屬連結（網址：{base}）：")
    for r in rows:
        print(f"  {r['label']:<6} {base}/?code={r['code']}")
    print(f"\n已存成 {CSV_PATH.relative_to(ROOT)}")
    print("注意：快速通道每次重開網址都會變，重開 share.sh 後請重新執行 links 產生新連結（邀請碼不變）")


def cmd_revoke(a, revoked=True):
    ok = invites.set_revoked(a.label, revoked)
    print(("已停用 " if revoked else "已恢復 ") + a.label.upper() if ok else f"找不到 {a.label}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create", help="建立邀請碼")
    c.add_argument("count", type=int)
    c.add_argument("--prefix", default="P", help="編號前綴（預設 P → P01、P02…）")
    c.add_argument("--note", default="", help="備註（例如組別），不要放姓名")
    c.add_argument("--base", help="分享網址（預設讀取 share.sh 目前的網址）")
    sub.add_parser("list", help="列出所有邀請碼")
    lk = sub.add_parser("links", help="列出每個人的專屬連結並存成 CSV")
    lk.add_argument("--base", help="分享網址（預設讀取 share.sh 目前的網址）")
    rv = sub.add_parser("revoke", help="停用某位受測者的邀請碼")
    rv.add_argument("label")
    rs = sub.add_parser("restore", help="恢復某位受測者的邀請碼")
    rs.add_argument("label")
    a = ap.parse_args()
    {"create": cmd_create, "list": cmd_list, "links": cmd_links,
     "revoke": lambda x: cmd_revoke(x, True), "restore": lambda x: cmd_revoke(x, False)}[a.cmd](a)


if __name__ == "__main__":
    main()
