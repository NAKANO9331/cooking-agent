// 環境資訊（放在頂部導覽列右側）：時間・位置・天氣・飲食建議；手機上只留時間、城市與氣溫
// 位置：瀏覽器定位或手動選的縣市（../location.js），點城市名稱就能改；後端用同一個位置查天氣、給對話參考
import { useEffect, useState } from 'react';
import { ChevronDown, MapPin } from 'lucide-react';
import { api } from '../api';
import { TW_CITIES, locate, setCity, useLocation } from '../location';

// 天氣 → 飲食功效標籤
function healthTag(desc, temp) {
  const d = desc || '';
  const t = Number(temp ?? 20);
  if (/雨|雪|陰|霧|溼|濕/.test(d)) return { label: '宜祛溼暖胃', cls: 'bg-teal-500/10 text-teal-300' };
  if (t >= 30) return { label: '宜消暑補水', cls: 'bg-sky-500/10 text-sky-300' };
  if (t <= 10) return { label: '宜暖身熱湯', cls: 'bg-orange-500/10 text-orange-300' };
  if (/晴/.test(d)) return { label: '宜清爽時令', cls: 'bg-emerald-500/10 text-emerald-300' };
  return null;
}

export default function EnvBar() {
  const [now, setNow] = useState(new Date());
  const [env, setEnv] = useState(null);       // { weather, location: { city, source } }
  const loc = useLocation();

  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 15000);
    return () => clearInterval(t);
  }, []);

  // 沒有手動選城市 → 每次打開都重新定位一次（人會移動）
  useEffect(() => { if (!loc.city) locate(); }, []);   // eslint-disable-line react-hooks/exhaustive-deps

  // 位置變了就重查天氣（位置跟著請求標頭送出）
  useEffect(() => {
    if (loc.status === 'locating') return undefined;
    let cancelled = false;
    api('/api/env/context', null, 'GET')
      .then(r => { if (!cancelled) setEnv(r); })
      .catch(() => { /* 靜默 */ });
    return () => { cancelled = true; };
  }, [loc.city, loc.lat, loc.lon, loc.status]);

  const h = now.getHours();
  const period = h < 6 ? '深夜' : h < 10 ? '早晨' : h < 14 ? '中午' : h < 17 ? '下午' : h < 21 ? '晚上' : '夜間';
  const weekdays = ['週日', '週一', '週二', '週三', '週四', '週五', '週六'];
  const season = [12, 1, 2].includes(now.getMonth() + 1) ? '冬' : [3, 4, 5].includes(now.getMonth() + 1) ? '春' : [6, 7, 8].includes(now.getMonth() + 1) ? '夏' : '秋';
  const timeStr = now.toLocaleTimeString('zh-TW', { hour: '2-digit', minute: '2-digit', hour12: false });
  const weather = env?.weather;
  const tag = weather ? healthTag(weather.desc, weather.temp_c) : null;
  const isDefault = !loc.city && env?.location?.source === 'default';
  const cityLabel = loc.city || env?.location?.city || '';
  const locTitle = loc.city ? `所在地：${loc.city}（手動選擇），點這裡更改`
    : isDefault ? '沒有取得定位，暫用預設城市。點這裡選擇你所在的城市'
      : '依目前定位，點這裡改選城市';

  return (
    <div className="flex items-center gap-2 text-xs text-slate-400 min-w-0">
      <time className="font-mono text-slate-300" dateTime={now.toISOString()}>{timeStr}</time>
      <span className="hidden sm:inline">{weekdays[now.getDay()]}・{period}・{season}季</span>
      {/* 城市＋氣溫：上面疊一個透明的原生選單，手機會跳出系統的選擇器 */}
      <label className="relative min-w-0 h-8 pl-1.5 pr-1 -mx-1 rounded-full inline-flex items-center gap-1 hover:bg-slate-800/70 cursor-pointer" title={locTitle}>
        <MapPin className={`size-3.5 shrink-0 ${isDefault ? 'text-amber-400' : 'text-slate-500'}`} strokeWidth={1.75} aria-hidden="true" />
        <span className="truncate text-slate-300">
          {loc.status === 'locating' && !cityLabel ? '定位中…' : cityLabel}
          {weather && <span className="hidden sm:inline"> {weather.desc}</span>}
          {weather && <> {weather.temp_c}°</>}
          {!weather && !env && <span className="text-slate-500"> 天氣載入中…</span>}
        </span>
        <ChevronDown className="size-3 shrink-0 text-slate-500" strokeWidth={2} aria-hidden="true" />
        <select
          value={loc.city || ''}
          onChange={e => setCity(e.target.value)}
          aria-label={`所在城市：${cityLabel || '未定位'}`}
          className="absolute inset-0 w-full opacity-0 cursor-pointer"
        >
          <option value="">自動定位{!loc.city && cityLabel && !isDefault ? `（${cityLabel}）` : ''}</option>
          {TW_CITIES.map(c => <option key={c} value={c}>{c}</option>)}
        </select>
      </label>
      {tag && <span className={`hidden md:inline text-[11px] px-2 py-0.5 rounded-full ${tag.cls}`}>{tag.label}</span>}
    </div>
  );
}
