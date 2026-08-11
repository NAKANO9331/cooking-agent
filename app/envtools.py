"""环境工具（MCP 风格）：时间/季节/天气 静默注入推荐上下文

- get_time_context(): 当前时间、星期、季节、节气附近提示
- get_weather(city): wttr.in 免费天气（无需 key，超时容错）
- build_env_context(city): 汇总环境上下文（供 LangGraph env_inject 节点）
"""
import json
import os
import urllib.request
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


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
    now = datetime.now()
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


def get_weather(city: str | None = None, lat: float | None = None, lon: float | None = None) -> dict | None:
    """wttr.in 免费天气（无需 key）。支持城市名或经纬度。失败返回 None（静默降级）。"""
    city = city or os.getenv("WEATHER_CITY", "")
    if lat is not None and lon is not None:
        target = f"{lat},{lon}"
        label = f"{lat:.2f},{lon:.2f}"
    elif city:
        target = urllib.request.quote(city)
        label = city
    else:
        return None
    try:
        url = f"https://wttr.in/{target}?format=j1&lang=zh"
        req = urllib.request.Request(url, headers={"User-Agent": "curl/8.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        cur = data.get("current_condition", [{}])[0]
        desc = cur.get("lang_zh", [{}])[0].get("value", cur.get("weatherDesc", [{}])[0].get("value", ""))
        return {
            "city": label,
            "temp_c": cur.get("temp_C"),
            "feels_c": cur.get("FeelsLikeC"),
            "desc": desc,
            "humidity": cur.get("humidity"),
            "wind": cur.get("windspeedKmph"),
            "hint": f"{label}现在{desc}，{cur.get('temp_C')}°C，体感{cur.get('FeelsLikeC')}°C。"
                   f"{'雨天/寒冷，适合热汤热菜' if any(w in desc for w in ('雨', '雪', '阴')) and int(cur.get('temp_C', 20) or 20) < 15 else ''}",
        }
    except Exception:
        return None


def build_env_context(city: str | None = None, lat: float | None = None, lon: float | None = None) -> dict:
    """汇总环境上下文（LangGraph env_inject 节点用 / 前台展示）"""
    ctx = {"time": get_time_context()}
    w = get_weather(city, lat, lon)
    if w:
        ctx["weather"] = w
    return ctx


if __name__ == "__main__":
    import json as _j
    ctx = build_env_context()
    print(_j.dumps(ctx, ensure_ascii=False, indent=1))
