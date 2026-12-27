// 多模態小工具：圖片壓縮、語音辨識（輸入）、語音合成（朗讀）
// 語音用瀏覽器內建 Web Speech API（Chrome / Edge / Safari），不需後端與 API Key

// 圖片壓到最長邊 1024px、JPEG 0.85，回傳 base64（不含 data: 前綴）
export async function compressImage(file, maxSide = 1024) {
  const img = await createImageBitmap(file);
  const scale = Math.min(1, maxSide / Math.max(img.width, img.height));
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(img.width * scale);
  canvas.height = Math.round(img.height * scale);
  canvas.getContext('2d').drawImage(img, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL('image/jpeg', 0.85).split(',')[1];
}

export const speechSupported = typeof window !== 'undefined'
  && !!(window.SpeechRecognition || window.webkitSpeechRecognition);
export const ttsSupported = typeof window !== 'undefined' && 'speechSynthesis' in window;

// 建立中文（台灣）語音辨識器；continuous=true 時會持續聆聽（做菜語音控制用）
export function createRecognizer({ onResult, onEnd, continuous = false }) {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) return null;
  const rec = new SR();
  rec.lang = 'zh-TW';
  rec.interimResults = !continuous;
  rec.continuous = continuous;
  rec.onresult = (e) => {
    const res = e.results[e.results.length - 1];
    onResult?.(res[0].transcript, res.isFinal);
  };
  rec.onend = () => onEnd?.();
  rec.onerror = () => onEnd?.();
  return rec;
}

// 朗讀：去掉 emoji 與 Markdown 符號，用台灣中文語音
// onEnd：唸完（或失敗）時呼叫；被下一次 speak / stopSpeaking 打斷的不會呼叫（語音對話靠它接著聽）
let speakToken = 0;
export function speak(text, { onEnd } = {}) {
  if (!ttsSupported || !text) { onEnd?.(); return; }
  const token = ++speakToken;
  window.speechSynthesis.cancel();
  const clean = text
    .replace(/[*#`>_~]/g, '')
    .replace(/〔\d+〕/g, '')
    .replace(/\p{Extended_Pictographic}/gu, '');
  const u = new SpeechSynthesisUtterance(clean);
  u.lang = 'zh-TW';
  const voice = window.speechSynthesis.getVoices().find(v => v.lang === 'zh-TW' || v.lang === 'zh_TW');
  if (voice) u.voice = voice;
  u.rate = 1.05;
  const done = () => { if (token === speakToken) { speakToken += 1; onEnd?.(); } };
  u.onend = done;
  u.onerror = done;
  window.speechSynthesis.speak(u);
}

export function stopSpeaking() {
  speakToken += 1;
  if (ttsSupported) window.speechSynthesis.cancel();
}
