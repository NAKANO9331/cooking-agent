// API 封裝（匿名模式：每台裝置以 X-Client-Id 區分；公開測試時附上邀請碼；帶上所在地查天氣）
import { accessHeaders } from './access';
import { analyticsHeaders } from './analytics';
import { locationHeaders } from './location';

const BASE = '';

const headers = () => ({ 'Content-Type': 'application/json', ...analyticsHeaders(), ...accessHeaders(), ...locationHeaders() });

async function failed(res) {
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && data.code === 'access_required') {
    window.dispatchEvent(new CustomEvent('access-required'));   // App 會切到輸入邀請碼的畫面
  }
  const err = new Error(data.detail || data.message || '請求失敗');
  err.status = res.status;
  return err;
}

async function api(path, body, method = 'POST') {
  const res = await fetch(BASE + path, {
    method,
    headers: headers(),
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw await failed(res);
  return res.json().catch(() => ({}));
}

/**
 * 串流對話（Server-Sent Events）：onEvent(name, data) 依序收到
 * status {label} → delta {text}… → done {reply, cards, suggestions, thread, turn_id}（或 error {message}）
 * signal：AbortController.signal，使用者按「停止」時中斷
 */
export async function streamChat(body, { onEvent, signal }) {
  const res = await fetch(BASE + '/api/chat/stream', {
    method: 'POST', headers: headers(), body: JSON.stringify(body), signal,
  });
  if (!res.ok) throw await failed(res);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = '';
  const flush = (block) => {
    let event = 'message';
    let data = '';
    for (const line of block.split('\n')) {
      if (line.startsWith('event:')) event = line.slice(6).trim();
      else if (line.startsWith('data:')) data += line.slice(5).trim();
    }
    if (data) onEvent(event, JSON.parse(data));
  };
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf('\n\n')) >= 0) {
      flush(buf.slice(0, i));
      buf = buf.slice(i + 2);
    }
  }
  if (buf.trim()) flush(buf);
}

// 對話列表與「重來」
export const listThreads = () => api('/api/chats', null, 'GET');
export const renameThread = (threadId, title) => api(`/api/chats/${threadId}`, { title }, 'PATCH');
export const deleteThread = (threadId) => api(`/api/chat/${threadId}`, null, 'DELETE');
// expect：畫面上的最後一則訊息（對不上後端就不刪，回 409）
export const rewindChat = (threadId, expect) => api(`/api/chat/${threadId}/rewind`, { expect });
export const getGreeting = () => api('/api/greeting', null, 'GET');

// saveToFridge=false：文字是由冰箱內容組成的，別再存回冰箱（否則數量會翻倍）
export const recommend = (text, { saveToFridge = true, meal } = {}) => api('/api/recommend', { text, top_n: 3, save_to_fridge: saveToFridge, meal });
export const getFridge = () => api('/api/fridge', null, 'GET');
// shelf_days：還能放幾天（照片清單上確認過的到期日）；不給就由後端依食材種類估算
export const addFridgeItem = ({ name, amount, unit, shelf_days }) => api('/api/fridge/items', { name, amount, unit, shelf_days });
export const removeFridgeItem = (name) => api('/api/fridge/items', { name }, 'DELETE');
export const clearFridge = () => api('/api/fridge', null, 'DELETE');
// 掃條碼：查商品 → 食材；放進冰箱時記住「條碼 → 食材」（items: [{code, name, amount?, unit}]）
export const lookupBarcode = (code) => api('/api/barcode/lookup', { code });
export const rememberBarcodes = (items) => api('/api/barcode/remember', { items });
export const generateShoppingList = (recipes) => api('/api/shopping-list/generate', { recipes });
export const specify = (dish) => api('/api/specify', { dish });
export const consume = (recipeId) => api('/api/fridge/consume', { recipe_id: recipeId });
export const undo = () => api('/api/undo', {});
export const getHistory = () => api('/api/history', null, 'GET');
export const getAuthStatus = () => api('/api/auth/status', null, 'GET');
export { api };
