#!/usr/bin/env bash
# 一鍵公開分享（使用者測試用）：啟動後端 + Cloudflare 快速通道，印出手機可以直接打開的 HTTPS 連結
#
#   bash scripts/ops/share.sh            # 前景執行，Ctrl+C 結束（同時關掉伺服器與通道）
#
# - 有個人邀請碼（scripts/ops/invites.py create）時，印出每位受測者的專屬連結（也存成 data/share-logs/invite-links.csv）；
#   否則用 .env 的 ACCESS_CODE（共用碼）。連結帶 ?code=，第一次打開就會記住，不用手動輸入
# - 個人碼：帳號跟著人走（換手機也一樣）；共用碼：每台手機各自的訪客帳號。對話與照片辨識有流量限制（.env 的 RATE_*）
# - 快速通道不需要 Cloudflare 帳號，但每次重新執行網址都會變；電腦要保持開機、不要睡眠
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
PORT="${PORT:-8000}"
CLOUDFLARED="$(command -v cloudflared || echo "$HOME/.local/bin/cloudflared")"
LOG_DIR="$ROOT/data/share-logs"
mkdir -p "$LOG_DIR"

[ -f .env ] || { echo "找不到 .env，請先 cp .env.example .env 並填入 API Key"; exit 1; }
[ -x "$CLOUDFLARED" ] || { echo "找不到 cloudflared，請先安裝：https://github.com/cloudflare/cloudflared/releases"; exit 1; }
[ -f frontend-app/dist/index.html ] || { echo "前端還沒建置，請先執行：cd frontend-app && npm run build"; exit 1; }

CODE="$(grep -E '^ACCESS_CODE=' .env | head -1 | sed -E 's/^ACCESS_CODE=//; s/[[:space:]]*#.*$//; s/[[:space:]]+$//')"
INVITES="$(.venv/bin/python -c "import sys; sys.path.insert(0, '.'); from app import invites; print(len(invites.list_all()))" 2>/dev/null || echo 0)"
if [ -z "$CODE" ] && [ "$INVITES" = "0" ]; then
  echo "注意：沒有個人邀請碼、.env 也沒有 ACCESS_CODE，任何拿到網址的人都能使用"
fi

PIDS=()
cleanup() {
  echo
  echo "正在關閉…"
  for p in "${PIDS[@]:-}"; do [ -n "$p" ] && kill "$p" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# 1. 後端：已經在跑就沿用（例如你另外開了 uvicorn）
if curl -fs "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then
  echo "後端已經在 $PORT 埠執行，直接沿用（如果剛改過程式碼，請先關掉它再執行本腳本）"
else
  .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT" >"$LOG_DIR/server.log" 2>&1 &
  PIDS+=($!)
  for _ in $(seq 1 60); do curl -fs "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1 && break; sleep 0.5; done
  curl -fs "http://127.0.0.1:$PORT/api/health" >/dev/null || { echo "後端啟動失敗，看 $LOG_DIR/server.log"; exit 1; }
  echo "後端已啟動（紀錄：$LOG_DIR/server.log）"
fi

# 2. Cloudflare 快速通道（自動 HTTPS，語音輸入、複製清單等功能才能在手機上用）
: >"$LOG_DIR/tunnel.log"
"$CLOUDFLARED" tunnel --no-autoupdate --url "http://127.0.0.1:$PORT" >"$LOG_DIR/tunnel.log" 2>&1 &
PIDS+=($!)
URL=""
for _ in $(seq 1 60); do
  URL="$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' "$LOG_DIR/tunnel.log" | head -1 || true)"
  [ -n "$URL" ] && break
  sleep 0.5
done
[ -n "$URL" ] || { echo "通道建立失敗，看 $LOG_DIR/tunnel.log"; exit 1; }

# 等通道真的能連上（新網址的 DNS 有時要等 30 秒到 1 分鐘才生效）
READY=""
for _ in $(seq 1 90); do curl -fs "$URL/api/health" >/dev/null 2>&1 && { READY=1; break; }; sleep 1; done
[ -n "$READY" ] || echo "（網址剛建立，DNS 可能還沒生效；如果打不開，請等一分鐘再試）"

LINK="$URL/${CODE:+?code=$CODE}"
echo "$LINK" >"$LOG_DIR/share-url.txt"
echo
echo "========================================================"
if [ "$INVITES" != "0" ]; then
  echo "  冰箱清庫存 使用者測試：每位受測者的專屬連結（手機直接打開）"
  echo
  .venv/bin/python scripts/ops/invites.py links --base "$URL" | sed 's/^/  /'
  [ -n "$CODE" ] && echo && echo "  共用連結（不分人，依裝置區分）：$LINK"
else
  echo "  冰箱清庫存 使用者測試連結（手機直接打開）："
  echo
  echo "  $LINK"
  echo
  echo "  邀請碼：${CODE:-（未設定）}（連結已帶邀請碼；只拿到網址的人打開後輸入即可）"
fi
echo "========================================================"
echo "  管理邀請碼：.venv/bin/python scripts/ops/invites.py list | create N | revoke P03"
echo "  看使用數據：.venv/bin/python scripts/ops/analytics_report.py --days 7"
echo "  按 Ctrl+C 結束分享"

wait
