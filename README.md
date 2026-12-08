# 冰箱清庫存：冰箱料理對話助理

用聊天、拍照或掃條碼告訴它冰箱裡有什麼，它會推薦能做的菜、提醒快過期的食材，做菜時一步一步帶你做。

線上試用：https://cooking-agent-six.vercel.app （需要進入碼）

## 功能

- **對話推薦**：說出手邊的食材或直接用冰箱庫存，推薦菜色、步驟、缺料替代
- **選時段**：早餐／午餐／晚餐／宵夜，例如「用今天剩下的食材做個宵夜」，會挑 20 分鐘內、清淡、不用再買的菜
- **冰箱管理**：拍照、條碼、文字錄入食材，有效期限提醒
- **記得你**：忌口、口味、家庭人數、做過的菜

## 本機執行

```bash
pip install -r requirements.txt
cp .env.example .env        # 填入 CHAT_API_KEY（拍照功能另填 VISION_API_KEY）
cd frontend-app && npm install && npm run build && cd ..
uvicorn app.main:app --port 8000
```

打開 http://127.0.0.1:8000

## 部署

專案已連接 Vercel，推送到 GitHub 的 `master` 分支就會自動部署。資料庫用 Neon Postgres，API 金鑰設在 Vercel 的環境變數，不放在程式碼裡。

## 技術

FastAPI、React（Vite）、LangGraph、向量檢索（bge-small-zh），資料庫用 SQLite（本機）或 Postgres（雲端）。

## 資料來源

- 菜譜：OCR 自家常菜書籍並經 LLM 結構化（原書文本不隨倉庫分發）
- 營養：食物成分表、USDA；保鮮期：FDA Cold Food Storage Chart 等

僅供個人學習使用，菜譜內容版權歸原出版社所有。
