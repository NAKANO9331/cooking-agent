# 前端

React 19 + Vite + Tailwind CSS，建置為可安裝的手機 PWA。

```bash
npm ci
npm run dev       # 開發伺服器
npm run lint      # oxlint
npm run build     # 輸出至 dist/，由後端或 CDN 提供
```

| 路徑 | 內容 |
|---|---|
| `src/App.jsx` | 頁面組合與冰箱狀態 |
| `src/api.js` | 後端 API 與 SSE 串流 |
| `src/components/` | 對話、冰箱、條碼、做菜模式等元件 |
| `src/barcode.js`、`src/media.js` | 條碼解碼、圖片壓縮 |
| `public/` | 圖示與 manifest |
