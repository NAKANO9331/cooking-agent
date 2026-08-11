// 前台环境信息栏：时间/星期/季节 + 天气（浏览器定位）+ 位置
import { useEffect, useState } from 'react';
import { api } from '../api';

export default function EnvBar() {
  const [now, setNow] = useState(new Date());
  const [weather, setWeather] = useState(null);
  const [loc, setLoc] = useState(null);
  const [cityName, setCityName] = useState('');

  // 时钟实时刷新
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);

  // 获取天气：优先浏览器定位 → 经纬度查天气 → 失败回退配置城市
  useEffect(() => {
    let cancelled = false;
    const fetchWeather = async (lat, lon) => {
      try {
        const q = lat != null ? `?lat=${lat}&lon=${lon}` : '';
        const r = await api('/api/env/context' + q, null, 'GET');
        if (!cancelled) {
          setWeather(r.weather || null);
          setLoc(lat != null ? { lat, lon } : null);
        }
      } catch (e) { /* 静默 */ }
    };
    if (navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const { latitude, longitude } = pos.coords;
          setLoc({ lat: latitude, lon: longitude });
          // 反查城市名（bigdatacloud 免费反向地理编码）
          fetch(`https://api.bigdatacloud.net/data/reverse-geocode-client?latitude=${latitude}&longitude=${longitude}&localityLanguage=zh`)
            .then(r => r.json())
            .then(d => { if (!cancelled) setCityName(d.city || d.locality || ''); })
            .catch(() => {});
          fetchWeather(latitude, longitude);
        },
        () => fetchWeather(null, null), // 定位被拒 → 用配置城市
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
  const timeStr = now.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false });

  return (
    <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-1.5 px-1 text-xs text-slate-400">
      <span className="flex items-center gap-1.5">
        <span className="text-emerald-400">🕐</span>
        <span className="font-mono text-slate-300">{timeStr}</span>
        <span>{weekdays[now.getDay()]} · {period} · {season}季</span>
      </span>
      {loc && (
        <span className="flex items-center gap-1">📍 {cityName || `${loc.lat.toFixed(2)}, ${loc.lon.toFixed(2)}`}</span>
      )}
      {weather && (
        <span className="flex items-center gap-1.5">
          🌤 {weather.desc} {weather.temp_c}°C
          <span className="text-slate-600">体感{weather.feels_c}°C</span>
          {weather.humidity && <span className="text-slate-600">💧{weather.humidity}%</span>}
        </span>
      )}
    </div>
  );
}
