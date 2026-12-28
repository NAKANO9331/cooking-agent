# Chef Neko

依冰箱庫存、口味與忌口推薦菜色，並逐步引導完成料理的對話 Agent。

線上版本：<https://cooking-agent-six.vercel.app>（需要邀請碼）

<p align="center">
  <img src="docs/images/home.webp" width="24%" alt="首頁">
  <img src="docs/images/fridge.webp" width="24%" alt="庫存管理">
  <img src="docs/images/chat.webp" width="24%" alt="對話推薦">
  <img src="docs/images/cook.webp" width="24%" alt="做菜模式">
</p>

## 功能

- **食材錄入**：拍照辨識、條碼查詢或手動輸入，並追蹤保存期限
- **對話推薦**：依庫存、餐別與忌口推薦，菜色均來自菜譜庫
- **做菜模式**：分步驟引導與計時，完成後經同意扣減庫存
- **長期記憶**：記住忌口、喜好與最近做過的菜

## 架構

```mermaid
flowchart LR
    UI[React PWA] <-->|HTTP / SSE| API[FastAPI]
    API <--> AGENT[LangGraph Agent]
    AGENT --> GUARD[工具守門] --> TOOLS[工具] --> AGENT
    AGENT --> VERIFY[回覆檢查]
    TOOLS --> ENGINE[規則引擎 + RAG]
    TOOLS --> DB[(SQLite / PostgreSQL)]
```

模型負責理解與說明；食材比對、忌口排除與庫存增減由程式執行。詳見 [Agent 設計](docs/agent.md)。

| 層級 | 技術 |
|---|---|
| 前端 | React、Vite、Tailwind CSS |
| 後端 | FastAPI、LangGraph、PostgreSQL |
| 模型 | 對話與視覺可切換 OpenAI、Google、DeepSeek 等；bge-small-zh（檢索） |
| 整合 | Model Context Protocol、Open Food Facts |

## 專案結構

```text
api/        部署進入點
app/        後端
  agent/      對話狀態圖、工具、守門與回覆檢查
  recommend/  菜譜比對與推薦
  retrieval/  向量檢索與知識庫
  kitchen/    冰箱、偏好、購物清單
  intake/     照片與條碼錄入
  core/       資料庫、存取控制、數據
data/       菜譜、知識、向量索引
docs/       設計與測試文件
frontend/   前端
scripts/    資料處理與維運工具
tests/      單元測試；eval/ 為真實模型評測
```

## 快速開始

需求：Python 3.10 以上、Node.js 22。

```bash
pip install -r requirements.txt
cp .env.example .env                       # 填入 CHAT_MODEL 與對應的金鑰
(cd frontend && npm ci && npm run build)
uvicorn app.main:app --port 8000
```

其他設定見 [.env.example](.env.example)。推送到 `master` 會自動部署至 Vercel。

## 測試

```bash
pip install -r tests/requirements.txt
python -m pytest -q tests                  # 單元測試
python tests/eval/run_eval.py --repeat 3   # 真實模型評測
```

58 個對話案例以 gpt-6-luna 各執行 5 次，通過 289/290（99.7%）；5 種模型故障情境下沒有謊報或誤導。方法、結果與限制見 [測試報告](docs/testing.md)。

## 授權

供課程與個人學習使用；菜譜內容版權歸原出版社所有。
