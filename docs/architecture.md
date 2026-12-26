# 系統架構

## 設計原則

1. **模型不做決定性的事。** 食材比對、忌口排除、庫存增減由規則執行，模型負責理解與說明。
2. **寫入要可追溯。** 庫存與偏好的變更寫入操作紀錄，可撤銷；扣庫存需要使用者同意。
3. **失敗可降級。** 檢索、天氣、偏好讀取失敗時略過該資訊，不中斷主流程。

## 模組

| 層 | 檔案 | 職責 |
|---|---|---|
| 介面 | `app/main.py`、`app/access.py`、`app/auth.py` | 路由、邀請碼、流量限制、身分、資料庫連線 |
| 對話 | `app/chat.py`、`app/chat_tools.py`、`app/chat_extras.py`、`app/chat_memory.py`、`app/chat_threads.py` | 狀態圖、工具、摘要、對話紀錄 |
| 控制 | `app/agent/` | 工具守門、回覆檢查、補充準則 |
| 推薦 | `app/graph.py`、`app/recipes.py`、`app/meals.py`、`app/optimize.py`、`app/engine.py` | 候選檢索、比對評分、餐別、搭配校驗 |
| 檢索 | `app/rag.py`、`app/knowledge.py` | 向量檢索、知識與代換 |
| 庫存 | `app/fridge.py`、`app/history.py`、`app/profile.py`、`app/shopping.py` | 冰箱、撤銷、偏好、購物清單 |
| 錄入 | `app/vision.py`、`app/barcode.py`、`app/sanitize.py` | 照片、條碼、清洗 |
| 數據 | `app/analytics.py`、`app/invites.py` | 匿名統計、回饋、Agent 軌跡、邀請碼 |
| 在地化 | `app/locale_tw.py`、`app/envtools.py` | 台灣用語對照、時間與天氣 |

菜譜庫以內部用語（簡體）儲存，進出介面時由 `locale_tw` 轉換為台灣用語。

## 推薦流程

```text
環境（時間、天氣）→ 語意檢索 → 規則比對與評分 → 搭配校驗 → 輸出卡片
```

- 忌口為硬性條件；不喜歡的主食材排除，喜好加分。
- 平日中午與深夜會自動偏好 20 分鐘內的菜。使用者未指定時間、又因此用不到其食材時，工具會放寬一次並告知。
- 工具回傳每道菜用到的食材 `uses` 與沒用到的 `unused_ingredients`，讓模型據實說明，不反覆搜尋。

## 資料儲存

本機使用 SQLite，正式環境使用 PostgreSQL，由 `DB_BACKEND` 切換；SQL 差異在 `app/auth.py` 統一轉換。對話狀態由 LangGraph checkpointer 保存。匿名統計預設不保存對話原文，逾期自動清除，使用者可要求刪除。

## 部署

正式環境為 Vercel（新加坡區）與 Neon PostgreSQL：靜態檔由 CDN 提供，其餘請求轉到 `api/index.py`。向量模型 `data/models_flat/` 與索引隨程式部署，冷啟動不需下載。`Dockerfile` 可用於其他容器平台。
