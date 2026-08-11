"""验证环境 API（经纬度天气）"""
import json
import urllib.request

with urllib.request.urlopen("http://127.0.0.1:8000/api/env/context?lat=39.9&lon=116.4", timeout=30) as r:
    ctx = json.loads(r.read().decode("utf-8"))
print("时间:", ctx["time"]["hint"])
w = ctx.get("weather")
if w:
    print(f"天气: {w['desc']} {w['temp_c']}°C 体感{w['feels_c']}°C 湿度{w.get('humidity')}%")
else:
    print("天气: 不可用（无网络/配置）")
