"""环境感知工具：时间/季节/天气 静默注入推荐上下文（台湾在地化）

- get_time_context(): 台湾时区（Asia/Taipei，可用 APP_TIMEZONE 改）当前时间、星期、季节
- get_weather(city): wttr.in 免费天气（无需 key，超时容错，按地点缓存 10 分钟）；默认城市 WEATHER_CITY=新竹
- build_env_context(city, lat, lon): 汇总环境上下文（供 LangGraph 环境节点、对话机器人的系统提示与前台）

使用者位置由前端随每个请求带来（main.user_location）：手动选的城市，或浏览器定位的经纬度；
经纬度先对应到最近的台湾县市（nearest_city），天气按城市查、按城市缓存。都没有才用 WEATHER_CITY
"""
import json
import math
import os
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

TZ = ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Taipei"))

# 台湾城市中文名 → wttr.in 查询名（中文名直接查常被地理编码到别处）
TW_CITIES = {
    "台北": "Taipei", "臺北": "Taipei", "新北": "New Taipei", "基隆": "Keelung",
    "桃园": "Taoyuan", "桃園": "Taoyuan", "新竹": "Hsinchu", "苗栗": "Miaoli",
    "台中": "Taichung", "臺中": "Taichung", "彰化": "Changhua", "南投": "Nantou",
    "云林": "Yunlin", "雲林": "Yunlin", "嘉义": "Chiayi", "嘉義": "Chiayi",
    "台南": "Tainan", "臺南": "Tainan", "高雄": "Kaohsiung", "屏东": "Pingtung", "屏東": "Pingtung",
    "宜兰": "Yilan", "宜蘭": "Yilan", "花莲": "Hualien", "花蓮": "Hualien",
    "台东": "Taitung", "臺東": "Taitung", "澎湖": "Penghu", "金门": "Kinmen", "金門": "Kinmen",
}


# 县市政府所在地（经纬度），用来把浏览器定位对应到县市；键是内部（简体）名
TW_CITY_COORDS = {
    "台北": (25.0375, 121.5637), "新北": (25.0120, 121.4657), "基隆": (25.1276, 121.7392),
    "桃园": (24.9936, 121.3010), "新竹": (24.8138, 120.9675), "苗栗": (24.5602, 120.8214),
    "台中": (24.1477, 120.6736), "彰化": (24.0518, 120.5161), "南投": (23.9609, 120.9719),
    "云林": (23.7092, 120.4313), "嘉义": (23.4801, 120.4491), "台南": (22.9999, 120.2270),
    "高雄": (22.6273, 120.3014), "屏东": (22.6762, 120.4929), "宜兰": (24.7021, 121.7378),
    "花莲": (23.9871, 121.6015), "台东": (22.7583, 121.1444), "澎湖": (23.5711, 119.5793),
    "金门": (24.4368, 118.3186),
}
NEAREST_CITY_MAX_KM = 80   # 超过这个距离（不在台湾）就直接用经纬度查天气


def normalize_city(name: str | None) -> str | None:
    """「高雄市」「臺東縣」「台東」→ 内部名；不是台湾县市就返回 None（白名单：城市名会进系统提示）"""
    if not name:
        return None
    from app.core.locale_tw import to_internal
    key = to_internal(str(name).strip()).replace("臺", "台")
    key = key.removesuffix("市").removesuffix("县")
    return key if key in TW_CITY_COORDS else None


def _km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def nearest_city(lat: float, lon: float) -> str | None:
    """经纬度 → 最近的台湾县市；离所有县市都太远（不在台湾）返回 None"""
    city, dist = min(((c, _km((lat, lon), xy)) for c, xy in TW_CITY_COORDS.items()), key=lambda t: t[1])
    return city if dist <= NEAREST_CITY_MAX_KM else None


def _season(month: int) -> str:
    if month in (3, 4, 5):
        return "春季"
    if month in (6, 7, 8):
        return "夏季"
    if month in (9, 10, 11):
        return "秋季"
    return "冬季"


def get_time_context() -> dict:
    """当前时间上下文（静默注入，无需用户操作）"""
    now = datetime.now(TZ)
    weekday_cn = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][now.weekday()]
    hour = now.hour
    if hour < 6:
        period = "深夜"
    elif hour < 10:
        period = "早晨"
    elif hour < 14:
        period = "中午"
    elif hour < 17:
        period = "下午"
    elif hour < 21:
        period = "晚上"
    else:
        period = "夜间"
    return {
        "datetime": now.strftime("%Y-%m-%d %H:%M"),
        "weekday": weekday_cn,
        "period": period,
        "season": _season(now.month),
        "month": now.month,
        "hint": f"现在是{_season(now.month)}的{weekday_cn}{period}，"
                f"{'适合快手菜' if period in ('早晨', '深夜') else '可正常安排一餐'}",
    }


WEATHER_TTL, WEATHER_FAIL_TTL = 600, 120
_weather_cache: dict[str, tuple[float, dict | None]] = {}


def get_weather(city: str | None = None, lat: float | None = None, lon: float | None = None) -> dict | None:
    """wttr.in 免费天气（无需 key）。支持城市名或经纬度。失败返回 None（静默降级）。
    按查询地点缓存（成功 10 分钟、失败 2 分钟），不会每句话都打外部 API"""
    city = city or os.getenv("WEATHER_CITY", "新竹")
    if lat is not None and lon is not None:
        target = f"{lat:.2f},{lon:.2f}"
        label = None   # 用 wttr.in 回传的最近地名
    elif city:
        target = urllib.request.quote(TW_CITIES.get(city.replace("市", "").replace("县", ""), city))
        label = city
    else:
        return None
    hit = _weather_cache.get(target)
    if hit and time.time() - hit[0] < (WEATHER_TTL if hit[1] else WEATHER_FAIL_TTL):
        return hit[1]
    result = _fetch_weather(target, label)
    _weather_cache[target] = (time.time(), result)
    return result


def _fetch_weather(target: str, label: str | None) -> dict | None:
    try:
        url = f"https://wttr.in/{target}?format=j1&lang=zh-tw"
        req = urllib.request.Request(url, headers={"User-Agent": "curl/8.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        cur = data.get("current_condition", [{}])[0]
        if label is None:
            area = (data.get("nearest_area") or [{}])[0]
            label = ((area.get("areaName") or [{}])[0].get("value") or target)
        desc = (cur.get("lang_zh-tw") or cur.get("lang_zh") or cur.get("weatherDesc") or [{}])[0].get("value", "")
        temp = int(cur.get("temp_C", 25) or 25)
        if any(w in desc for w in ("雨", "雪", "阴", "陰")) and temp < 18:
            advice = "湿冷天气，适合热汤热菜"
        elif temp >= 30:
            advice = "天气炎热，适合清爽凉拌、少油快手菜"
        else:
            advice = ""
        return {
            "city": label,
            "temp_c": cur.get("temp_C"),
            "feels_c": cur.get("FeelsLikeC"),
            "desc": desc,
            "humidity": cur.get("humidity"),
            "wind": cur.get("windspeedKmph"),
            "hint": f"{label}现在{desc}，{cur.get('temp_C')}°C，体感{cur.get('FeelsLikeC')}°C。{advice}",
        }
    except Exception:
        return None


def build_env_context(city: str | None = None, lat: float | None = None, lon: float | None = None) -> dict:
    """汇总环境上下文（LangGraph env_inject 节点用 / 前台展示）

    location.source：manual 使用者选的城市 / gps 浏览器定位 / default 没有位置，用 WEATHER_CITY
    """
    ctx = {"time": get_time_context()}
    city = normalize_city(city)
    if city:
        source = "manual"
    elif lat is not None and lon is not None:
        source = "gps"
        city = nearest_city(lat, lon)
        if city:
            lat = lon = None   # 在台湾：按县市查（标签是县市名，同城共用缓存）
    else:
        source = "default"
    w = get_weather(city, lat, lon)
    ctx["location"] = {"city": (w or {}).get("city") or city or os.getenv("WEATHER_CITY", "新竹"), "source": source}
    if w:
        ctx["weather"] = w
    return ctx


if __name__ == "__main__":
    import json as _j
    ctx = build_env_context()
    print(_j.dumps(ctx, ensure_ascii=False, indent=1))
