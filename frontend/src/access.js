// 邀請碼（公開分享做使用者測試時）：分享連結帶 ?code=XXXX，第一次打開就記住，之後自動附在每個請求上
const CODE_KEY = 'cooking-access-code';
let memoryCode = '';

export function getAccessCode() {
  try { return localStorage.getItem(CODE_KEY) || memoryCode; } catch (e) { return memoryCode; }
}

export function setAccessCode(code) {
  memoryCode = (code || '').trim().toUpperCase();
  try { localStorage.setItem(CODE_KEY, memoryCode); } catch (e) { /* 無痕模式：只記在這次開啟期間 */ }
}

export function accessHeaders() {
  const code = getAccessCode();
  return code ? { 'X-Access-Code': code } : {};
}

// 網址上的 ?code= 存起來後立刻從網址列拿掉，避免截圖或轉傳時外流
(function captureFromUrl() {
  try {
    const url = new URL(window.location.href);
    const code = url.searchParams.get('code');
    if (!code) return;
    setAccessCode(code);
    url.searchParams.delete('code');
    window.history.replaceState(null, '', url.pathname + url.search + url.hash);
  } catch (e) { /* 忽略 */ }
})();
