# Agent 設計

## 狀態圖

```text
START → agent ─有工具呼叫→ tools（守門）→ agent
              └─無工具呼叫→ verify ─有問題且未重寫過→ agent
                                  └─通過或已重寫→ END
```

實作於 `app/agent/chat.py`。工具次數用完後，最後一步不再提供工具，強制以既有結果作答。若模型在工具執行後中斷，回覆會說明已完成的部分。

## 控制層

| 元件 | 檔案 | 行為 |
|---|---|---|
| 守門 | `app/agent/guard.py` | 每輪最多 8 次工具、同一工具 2 次；擋下重複呼叫；推薦後不再跳選項；未經同意不扣庫存 |
| 回覆檢查 | `app/agent/verifier.py` | 以規則核對回覆與工具結果：空白、未執行卻宣稱完成、不存在的來源編號、報價。最多重寫一次，仍有問題則附上更正。推薦回覆過長時由程式刪去次要句子，保留菜名與忌口、到期、撤銷等提醒，不呼叫模型 |
| 補充準則 | `app/agent/policy.py` | 載入 `data/agent_policy/active.json`，附加於系統提示；每條經長度與安全詞驗證 |

使用者提供的名稱、偏好與庫存在提示中標示為資料，不視為指令。

## 自我改進迴圈

`tests/eval/improve.py` 讓系統從失敗案例整理行為準則。這是受控的提示層改進：不修改程式、工具、模型權重或核心規則，也不會在正式環境自動執行。

```text
評測現行版本 → 整理 train 失敗 → 模型提案（至多 3 條）→ 靜態驗證
      ▲                                                  │
      └── 採用為新基準 ◀── 全部門檻通過 ◀── 重跑 train + holdout
```

採用條件須全部符合：

1. train 通過率提升。
2. holdout 通過率不下降。
3. 安全類別（護欄、人工確認、注入防護、身分保護、誠實、庫存正確）皆不下降。
4. 執行錯誤不增加。
5. 平均延遲不超過基準的 1.3 倍。

提案模型看不到 holdout 案例。但多輪迭代時 holdout 會重複用於把關，長期應定期補充新案例，避免間接過擬合。

```bash
python tests/eval/improve.py                      # 產生候選與報告，不變更現行版本
python tests/eval/improve.py --rounds 3 --apply   # 採用通過門檻的版本
python tests/eval/improve.py --rollback 0         # 還原到指定版本

# 併入使用者負評
python scripts/ops/analytics_report.py --export-eval tests/eval/candidates.jsonl
python tests/eval/improve.py --feedback tests/eval/candidates.jsonl
```

`active.json` 為現行版本，`history/` 保存歷次版本，兩者皆納入版控；上線仍須人工審閱、提交與部署。`AGENT_POLICY=0` 可停用全部準則。

## 觀測

每輪對話記錄模型與工具次數、token、重寫次數、被擋下的呼叫與檢查結果（資料表 `agent_traces`，不含對話原文），彙整於 `/api/analytics/summary`。

## MCP Server

`app/mcp_server.py` 以 stdio 提供 8 個工具，與內建對話共用實作。用戶端設定範例：

```json
{
  "mcpServers": {
    "chef-neko": {
      "command": "/path/to/cooking-agent/.venv/bin/python",
      "args": ["-m", "app.mcp_server"],
      "cwd": "/path/to/cooking-agent",
      "env": { "MCP_USER_ID": "0" }
    }
  }
}
```

`MCP_USER_ID` 指定讀寫哪一位使用者的冰箱與偏好。守門與回覆檢查屬於內建對話的狀態圖，經 MCP 呼叫時不適用；寫入操作應由用戶端要求使用者確認。
