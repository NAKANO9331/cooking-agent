// 高质感环境感知胶囊（美化1.0）：脉冲灯 + 时间 + 位置 + 天气 + 功效标签
import { useEffect, useState } from 'react';
import { api } from '../api';

// 天气 → 饮食功效标签
function healthTag(desc, temp) {
  const d = desc || '';
  const t = Number(temp ?? 20);
  if (/雨|雪|阴|雾|湿/.test(d)) return { label: '宜祛湿暖胃', cls: 'bg-teal-500/10 text-teal-300 border-teal-500/20' };
  if (t >= 30) return { label: '宜消暑补水', cls: 'bg-sky-500/10 text-sky-300 border-sky-500/20' };
  if (t <= 10) return { label: '宜暖身热汤', cls: 'bg-orange-500/10 text-orange-300 border-orange-500/20' };
  if (/晴/.test(d)) return { label: '宜清爽时令', cls: 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20' };
  return null;
}

export default function EnvBar() {
  const [now, setNow] = useState(new Date());
  const [weather, setWeather] = useState(null);
  const [cityName, setCityName] = useState('');

  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    let cancelled = false;
    const fetchWeather = async (lat, lon) => {
      try {
        const q = lat != null ? `?lat=${lat}&lon=${lon}` : '';
        const r = await api('/api/env/context' + q, null, 'GET');
        if (!cancelled) setWeather(r.weather || null);
      } catch (e) { /* 静默 */ }
    };
    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const { latitude, longitude } = pos.coords;
          fetch(`https://api.bigdatacloud.net/data/reverse-geocode-client?latitude=${latitude}&longitude=${longitude}&localityLanguage=zh`)
            .then(r => r.json())
            .then(d => { if (!cancelled) setCityName(d.city || d.locality || ''); })
            .catch(() => {});
          fetchWeather(latitude, longitude);
        },
        () => fetchWeather(null, null),
        { timeout: 6000 }
      );
    } else {
      fetchWeather(null, null);
    }
    return () => { cancelled = true; };
  }, []);

  const h = now.getHours();
  const period = h < 6 ? '深夜' : h < 10 ? '早晨' : h < 14 ? '中午' : h < 17 ? '下午' : h < 21 ? '晚上' : '夜间';
  const weekdays = ['周日', '周一', '周二', '周三', '周四', '周五', '周六'];
  const season = [12, 1, 2].includes(now.getMonth() + 1) ? '冬' : [3, 4, 5].includes(now.getMonth() + 1) ? '春' : [6, 7, 8].includes(now.getMonth() + 1) ? '夏' : '秋';
  const timeStr = now.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false });
  const tag = weather ? healthTag(weather.desc, weather.temp_c) : null;

  return (
    <div className="flex items-center justify-center mb-6">
      <div className="inline-flex items-center gap-2.5 px-4 py-1.5 rounded-full bg-slate-900/90 border border-slate-700/60 text-xs shadow-lg backdrop-blur-md">
        <span className="flex items-center gap-1.5 text-slate-300 font-mono">
          <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
          {timeStr} {weekdays[now.getDay()]} · {period} · {season}季
        </span>
        <span className="text-slate-700">|</span>
        {(cityName || weather?.city) && (
          <>
            <span className="flex items-center gap-1 text-emerald-400 font-semibold">📍 {cityName || weather.city}</span>
            <span className="text-slate-700">|</span>
          </>
        )}
        {weather ? (
          <span className="flex items-center gap-1 text-slate-300">
            {weather.desc} {weather.temp_c}°C
            {tag && (
              <span className={`text-[10px] px-1.5 py-0.5 rounded border font-normal ml-1 ${tag.cls}`}>{tag.label}</span>
            )}
          </span>
        ) : (
          <span className="text-slate-500">天气加载中…</span>
        )}
      </div>
    </div>
  );
}
