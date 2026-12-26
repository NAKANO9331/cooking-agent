# Chef Neko：冰箱料理對話助理

以對話、拍照或掃條碼記錄冰箱食材，依庫存、口味與忌口推薦菜色，並逐步引導完成料理。介面與回覆為繁體中文（台灣用語），可安裝為手機 PWA。

線上版本：<https://cooking-agent-six.vercel.app>（需要邀請碼）

## 目錄

- [功能](#功能)
- [系統架構](#系統架構)
- [專案結構](#專案結構)
- [快速開始](#快速開始)
- [設定](#設定)
- [測試與評測](#測試與評測)
- [部署](#部署)
- [文件](#文件)
- [資料來源與授權](#資料來源與授權)

## 功能

| 模組 | 說明 |
|---|---|
| 食材錄入 | 手動、拍照辨識、條碼查詢；一律經使用者確認後才寫入冰箱 |
| 庫存管理 | 效期估算與提醒、合併數量、撤銷上一步 |
| 對話推薦 | 依庫存、餐別、時間、忌口與偏好推薦；菜色一律來自菜譜庫 |
| 廚藝問答 | 檢索知識庫並標註來源；未收錄時明確說明 |
| 做菜模式 | 分步驟引導、計時、朗讀；完成後經同意扣減庫存 |
| 長期記憶 | 忌口、喜好、家庭人數、最近做過的菜 |
| MCP Server | 以 Model Context Protocol 對外提供同一套工具 |

## 系統架構

```text
React PWA ──HTTP / SSE──▶ FastAPI ──▶ LangGraph 對話 Agent ──▶ 工具（13 個）
                                        │                       │
                                        ├─ 守門 guard            ├─ 推薦引擎（規則 + RAG）
                                        ├─ 回覆檢查 verifier      ├─ 冰箱、偏好、購物清單
                                        └─ 補充準則 policy        └─ 知識檢索、代換、救援
                                                 ▲
             評測 run_eval ──▶ 自我改進 improve ───┘（通過回歸測試才採用）
```

模型負責理解與表達；食材比對、忌口排除、庫存增減由程式決定。細節見 [docs/architecture.md](docs/architecture.md) 與 [docs/agent.md](docs/agent.md)。

## 專案結構

```text
.
├── api/                  Vercel 進入點
├── app/                  後端
│   ├── agent/            Agent 控制層：守門、回覆檢查、補充準則
│   ├── main.py           FastAPI 路由
│   ├── chat.py           對話狀態圖、系統提示、串流
│   ├── chat_tools.py     Agent 工具
│   ├── graph.py          推薦流程（環境 → 檢索 → 規則 → 校驗）
│   ├── recipes.py        菜譜庫與食材比對
│   └── …                 冰箱、偏好、檢索、視覺、條碼、數據
├── data/                 菜譜、知識、營養、保鮮期、向量索引、準則版本
├── docs/                 設計與測試文件
├── eval/                 評測案例、評測程式、自我改進迴圈
├── frontend-app/         React + Vite 前端
├── scripts/
│   ├── data/             菜譜資料的擷取與結構化
│   └── ops/              邀請碼、分享、報表、資料庫遷移、檢查
└── tests/                單元與整合測試
```

## 快速開始

需求：Python 3.10 以上、Node.js 22。

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env                      # 至少填入 CHAT_API_KEY
(cd frontend-app && npm ci && npm run build)
uvicorn app.main:app --port 8000
```

開啟 <http://127.0.0.1:8000>。前端開發可另外執行 `cd frontend-app && npm run dev`。

## 設定

所有設定以環境變數提供，完整清單與說明見 [.env.example](.env.example)。

| 變數 | 必填 | 用途 |
|---|---|---|
| `CHAT_API_KEY`、`CHAT_BASE_URL`、`CHAT_MODEL` | 是（後兩者有預設值） | 對話模型，需支援 tool calling 的 OpenAI 相容 API |
| `VISION_API_KEY` | 否 | 拍照辨識食材 |
| `ACCESS_CODE` | 否 | 共用邀請碼；個人邀請碼以 `scripts/ops/invites.py` 管理 |
| `DB_BACKEND`、`PG*` | 否 | 改用 PostgreSQL；預設為 SQLite |
| `AGENT_MAX_TOOL_CALLS`、`AGENT_MAX_SAME_TOOL`、`AGENT_POLICY` | 否 | Agent 控制層 |

## 測試與評測

```bash
python -m pytest -q                       # 單元與整合測試，不呼叫外部模型
python eval/run_eval.py --repeat 3        # 真實模型評測，需要 CHAT_API_KEY
python eval/improve.py --rounds 3         # 自我改進迴圈，只產生候選與報告
```

| 評測（真實模型 deepseek-chat，每案例 3 次） | 通過率 | 執行錯誤 |
|---|---|---|
| 改版前，50 個案例 | 135/150（90.0%） | 4 |
| 改版後，同一份 50 個案例 | 144/150（96.0%） | 0 |
| 改版後，擴充為 58 個案例 | 170/174（97.7%） | 0 |

測試範圍、通過標準與已知限制見 [docs/testing.md](docs/testing.md)。

## 部署

- **Vercel（正式環境）**：推送到 `master` 會自動建置前端並部署 `api/index.py`；資料庫為 Neon PostgreSQL，金鑰設於平台的環境變數。
- **Docker**：`docker build -t chef-neko . && docker run --env-file .env -p 8080:8080 chef-neko`。

## 文件

| 文件 | 內容 |
|---|---|
| [docs/architecture.md](docs/architecture.md) | 模組分工、資料流、資料表、部署架構 |
| [docs/agent.md](docs/agent.md) | 對話狀態圖、控制層、自我改進迴圈、MCP Server |
| [docs/testing.md](docs/testing.md) | 測試計畫與結果 |
| [docs/fridge-intake.md](docs/fridge-intake.md) | 拍照與條碼錄入流程 |

## 資料來源與授權

- 菜譜：自家常菜書籍擷取並結構化，原書文本不隨倉庫分發，內容版權歸原出版社所有。
- 營養：食物成分表、USDA；保鮮期：FDA Cold Food Storage Chart 等；條碼：Open Food Facts。

本專案僅供課程與個人學習使用。
