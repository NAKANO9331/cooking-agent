// 使用者所在地：瀏覽器定位（GPS）或手動選的縣市。每個 API 請求都帶在標頭裡，後端據此查天氣、調整推薦
// - 手動選的優先（電腦上定位常失敗，或使用者不想給定位）
// - 定位只留到小數兩位（約 1 公里），夠對應縣市就好；記在瀏覽器裡，下次打開先用上次的位置
import { useSyncExternalStore } from 'react';

const KEY = 'cooking-location';
export const TW_CITIES = ['台北', '新北', '基隆', '桃園', '新竹', '苗栗', '台中', '彰化', '南投', '雲林',
  '嘉義', '台南', '高雄', '屏東', '宜蘭', '花蓮', '台東', '澎湖', '金門'];

function load() {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) || '{}');
    return { city: v.city || null, lat: v.lat ?? null, lon: v.lon ?? null, status: 'idle' };
  } catch (e) {
    return { city: null, lat: null, lon: null, status: 'idle' };
  }
}

let state = load();
const listeners = new Set();

function emit(patch) {
  state = { ...state, ...patch };
  try { localStorage.setItem(KEY, JSON.stringify({ city: state.city, lat: state.lat, lon: state.lon })); } catch (e) { /* 無痕模式 */ }
  listeners.forEach(l => l());
}

export function locationHeaders() {
  if (state.city) return { 'X-User-City': encodeURIComponent(state.city) };
  if (state.lat !== null && state.lon !== null) return { 'X-User-Location': `${state.lat},${state.lon}` };
  return {};
}

// status：idle | locating | ok | denied（拒絕或失敗）| unsupported（不支援，或不是 https）
export function locate() {
  if (!navigator.geolocation || !window.isSecureContext) {
    emit({ status: 'unsupported' });
    return;
  }
  emit({ status: 'locating' });
  navigator.geolocation.getCurrentPosition(
    (pos) => emit({
      lat: Math.round(pos.coords.latitude * 100) / 100,
      lon: Math.round(pos.coords.longitude * 100) / 100,
      status: 'ok',
    }),
    () => emit({ status: 'denied' }),
    { timeout: 8000, maximumAge: 10 * 60 * 1000 },
  );
}

// city 為 null：改回自動定位
export function setCity(city) {
  emit({ city: city || null });
  if (!city) locate();
}

const subscribe = (l) => { listeners.add(l); return () => listeners.delete(l); };
const snapshot = () => state;

export function useLocation() {
  return useSyncExternalStore(subscribe, snapshot);
}
