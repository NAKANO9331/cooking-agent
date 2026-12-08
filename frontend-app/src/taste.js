// 「我喜歡吃／我不喜歡吃」：全站共用一份（口味視窗、食譜卡片上的標註按鈕都讀寫這裡）
// 存在後端長期偏好 /api/profile，推薦時會優先喜歡的、避開不喜歡的；對話裡說「我不喜歡苦瓜」也會記進去
import { useSyncExternalStore } from 'react';
import { api } from './api';

let state = { likes: [], dislikes: [], loaded: false };
const listeners = new Set();

function emit(next) {
  state = next;
  listeners.forEach(l => l());
}

export async function loadTaste() {
  try {
    const p = await api('/api/profile', null, 'GET');
    emit({ likes: p.likes || [], dislikes: p.dislikes || [], loaded: true });
  } catch (e) { /* 讀不到就維持原狀 */ }
}

// 樂觀更新：先改畫面，存檔失敗再還原。連續改好幾項時只採用最後一次的回應（每次送的都是完整清單）
let seq = 0;
async function save(likes, dislikes) {
  const prev = state;
  const mine = ++seq;
  emit({ ...state, likes, dislikes });
  try {
    const p = await api('/api/profile', { likes, dislikes }, 'PUT');
    if (mine === seq) emit({ likes: p.likes || [], dislikes: p.dislikes || [], loaded: true });
    return true;
  } catch (e) {
    if (mine === seq) emit(prev);
    return false;
  }
}

// kind：'like' | 'dislike' | null（取消標註）；同一項只會在其中一邊
export function setTaste(term, kind) {
  const t = (term || '').trim();
  if (!t) return Promise.resolve(false);
  const likes = state.likes.filter(x => x !== t);
  const dislikes = state.dislikes.filter(x => x !== t);
  if (kind === 'like') likes.push(t);
  if (kind === 'dislike') dislikes.push(t);
  return save(likes, dislikes);
}

export function tasteOf(term) {
  if (state.likes.includes(term)) return 'like';
  if (state.dislikes.includes(term)) return 'dislike';
  return null;
}

const subscribe = (l) => { listeners.add(l); return () => listeners.delete(l); };
const snapshot = () => state;

export function useTaste() {
  return useSyncExternalStore(subscribe, snapshot);
}
