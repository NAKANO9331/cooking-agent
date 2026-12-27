# Chef Neko：冰箱料理對話助理

以對話、拍照或掃條碼記錄冰箱食材，依庫存、口味與忌口推薦菜色，並逐步引導完成料理。介面與回覆為繁體中文（台灣用語），可安裝為手機 PWA。

線上版本：<https://cooking-agent-six.vercel.app>（需要邀請碼）

## 目錄

- [介面展示](#介面展示)
- [功能](#功能)
- [技術](#技術)
- [系統架構](#系統架構)
- [專案結構](#專案結構)
- [快速開始](#快速開始)
- [設定](#設定)
- [測試與評測](#測試與評測)
- [部署](#部署)
- [資料來源與授權](#資料來源與授權)

## 介面展示

<table>
  <tr>
    <td align="center" width="33%"><img src="docs/images/home.webp" width="240" alt="首頁畫面"><br><b>首頁</b><br><sub>時段主題、所在地天氣與庫存提醒</sub></td>
    <td align="center" width="33%"><img src="docs/images/add.webp" width="240" alt="食材錄入畫面"><br><b>食材錄入</b><br><sub>拍照、條碼、手動；可一次新增多項</sub></td>
    <td align="center" width="33%"><img src="docs/images/fridge.webp" width="240" alt="庫存管理畫面"><br><b>庫存管理</b><br><sub>標示剩餘天數，快到期的排在前面</sub></td>
  </tr>
  <tr>
    <td align="center" width="33%"><img src="docs/images/chat.webp" width="240" alt="對話推薦畫面"><br><b>對話推薦</b><br><sub>依庫存推薦並提醒即期食材</sub></td>
    <td align="center" width="33%"><img src="docs/images/recipe.webp" width="240" alt="食譜卡片畫面"><br><b>食譜卡片</b><br><sub>標示已有與缺少的食材、熱量</sub></td>
    <td align="center" width="33%"><img src="docs/images/cook.webp" width="240" alt="做菜模式畫面"><br><b>做菜模式</b><br><sub>分步驟引導，附計時與朗讀</sub></td>
  </tr>
</table>

以上為系統實際執行畫面，冰箱內容為示範資料。

## 功能

| 模組 | 說明 |
|---|---|
| 食材錄入 | 手動、拍照辨識、條碼查詢；一律經使用者確認後才寫入冰箱 |
| 庫存管理 | 效期估算與提醒、合併數量、撤銷上一步 |
| 對話推薦 | 依庫存、餐別、時間、忌口與偏好推薦；菜色一律來自菜譜庫 |
| 廚藝問答 | 檢索知識庫並標註來源；未收錄時明確說明 |
| 做菜模式 | 分步驟引導、計時、朗讀；完成後經同意扣減庫存 |
| 長期記憶 | 忌口、喜好、家庭人數、最近做過的菜 |
| MCP Server | 以 Model Context Protocol 對外提供其中 8 個工具 |

## 技術

| 領域 | 採用技術 | 用途 |
|---|---|---|
| 前端 | React 19、Vite、Tailwind CSS | 手機優先的 PWA；以 Server-Sent Events 逐字顯示回覆 |
| 後端 | Python、FastAPI | REST 與串流 API、邀請碼、流量限制 |
| Agent | LangGraph、LangChain | 對話狀態圖、工具呼叫、跨請求的對話狀態保存 |
| 語言模型 | DeepSeek（OpenAI 相容介面） | 意圖理解與回覆生成，可由環境變數更換 |
| 檢索（RAG） | fastembed、bge-small-zh、NumPy | 菜譜與廚藝知識的語意檢索，本機運算向量 |
| 視覺 | 智譜 GLM-4.6V | 從照片辨識食材、數量與建議保存天數 |
| 條碼 | BarcodeDetector、zxing-wasm、Open Food Facts | 瀏覽器端解碼，後端查詢商品 |
| 語音 | Web Speech API | 語音輸入與朗讀 |
| 資料庫 | SQLite（本機）、PostgreSQL（正式環境） | 庫存、偏好、對話與匿名統計 |
| 外部整合 | Model Context Protocol | 將工具提供給其他 Agent 用戶端 |
| 品質 | pytest、oxlint、自建評測 | 單元測試、靜態檢查、真實模型行為評測 |

## 系統架構

```mermaid
flowchart LR
    UI[React PWA] -->|HTTP / SSE| API[FastAPI]
    API --> AGENT[對話 Agent]
    AGENT --> GUARD[工具守門]
    GUARD --> TOOLS[13 個工具]
    TOOLS --> AGENT
    AGENT --> VERIFY[回覆檢查]
    VERIFY -->|不符則重寫一次| AGENT
    VERIFY --> API
    TOOLS --> ENGINE[推薦引擎：規則 + RAG]
    TOOLS --> DB[(SQLite / PostgreSQL)]
    ENGINE --> DATA[(菜譜與知識庫)]
```

設計原則：

1. **模型不做決定性的事。** 模型負責理解與說明；食材比對、忌口排除、庫存增減由程式執行。
2. **寫入可追溯。** 庫存變更可撤銷，扣庫存前須取得使用者同意。
3. **限制由程式強制。** 工具次數、重複呼叫、未執行卻宣稱完成等情況由控制層處理，不只依賴提示詞。
4. **改進須通過回歸測試。** 自我改進迴圈從失敗案例提出準則，訓練與保留案例皆達標才採用。

推薦流程依序為：環境（時間、天氣）、語意檢索、規則比對與評分、搭配校驗。狀態圖、控制層、自我改進迴圈與 MCP Server 的設計見 [docs/agent.md](docs/agent.md)。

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
├── docs/                 Agent 設計、測試報告、介面截圖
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

- **Vercel（正式環境）**：推送到 `master` 會自動建置前端並部署 `api/index.py`；資料庫為 Neon PostgreSQL，金鑰設於平台的環境變數。`/api/health` 回報目前部署的提交編號。
- **Docker**：`docker build -t chef-neko . && docker run --env-file .env -p 8080:8080 chef-neko`。

## 資料來源與授權

- 菜譜：自家常菜書籍擷取並結構化，原書文本不隨倉庫分發，內容版權歸原出版社所有。
- 營養：食物成分表、USDA；保鮮期：FDA Cold Food Storage Chart 等；條碼：Open Food Facts。

本專案僅供課程與個人學習使用。
