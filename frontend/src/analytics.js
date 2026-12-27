// 使用數據收集（用於改進服務）：匿名 client id + 使用者選擇的隱私等級
// 等級：none 不收集 / basic 匿名統計（預設）/ full 另外分享對話原文（需主動勾選）
// 所有 API 請求都會帶 X-Client-Id 與 X-Analytics-Consent，後端依此決定記錄多少（app/core/analytics.py）
import { accessHeaders } from './access';

const CLIENT_KEY = 'cooking-client-id';
const CONSENT_KEY = 'cooking-analytics-consent';
export const CONSENT_LEVELS = ['none', 'basic', 'full'];

let memoryClientId = null;   // localStorage 不可用時（無痕模式等）只在這次開啟期間有效

export function getClientId() {
  try {
    let id = localStorage.getItem(CLIENT_KEY);
    if (!id) {
      id = randomId();
      localStorage.setItem(CLIENT_KEY, id);
    }
    return id;
  } catch (e) {
    memoryClientId ??= randomId();
    return memoryClientId;
  }
}

// 這個 ID 同時是訪客帳號的鑰匙（冰箱、偏好都綁在上面），所以用密碼學亂數，猜不到
function randomId() {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return 'c' + Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('');
}

/** 使用者是否已經做過選擇（沒選過要顯示隱私說明） */
export function hasChosenConsent() {
  try { return CONSENT_LEVELS.includes(localStorage.getItem(CONSENT_KEY)); } catch (e) { return false; }
}

export function getConsent() {
  try {
    const v = localStorage.getItem(CONSENT_KEY);
    return CONSENT_LEVELS.includes(v) ? v : 'basic';
  } catch (e) {
    return 'basic';
  }
}

export function setConsent(level) {
  if (!CONSENT_LEVELS.includes(level)) return;
  try { localStorage.setItem(CONSENT_KEY, level); } catch (e) { /* 無痕模式：不記憶 */ }
}

export function analyticsHeaders() {
  return { 'X-Client-Id': getClientId(), 'X-Analytics-Consent': getConsent() };
}

/** 功能使用事件（名稱需在後端白名單內）；失敗不影響使用 */
export function track(name, props = {}) {
  if (getConsent() === 'none') return;
  fetch('/api/events', {
    method: 'POST',
    keepalive: true,
    headers: { 'Content-Type': 'application/json', ...analyticsHeaders(), ...accessHeaders() },
    body: JSON.stringify({ name, props }),
  }).catch(() => { /* 忽略 */ });
}
