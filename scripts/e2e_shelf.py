"""HTTP 验证保鲜期"""
import json
import time
import urllib.request

BASE = "http://127.0.0.1:8000"


def call(method, path, data=None):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
    req = urllib.request.Request(BASE + path, data=body,
                                 headers={"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


call("POST", "/api/fridge/items", {"name": "鸡蛋", "amount": "5", "unit": "个"})
call("POST", "/api/fridge/items", {"name": "鸡肉", "amount": "1", "unit": "斤"})
call("POST", "/api/fridge/items", {"name": "菠菜", "amount": "2", "unit": "把"})
call("POST", "/api/fridge/items", {"name": "土豆", "amount": "3", "unit": "个"})
call("POST", "/api/fridge/items", {"name": "草莓", "amount": "1", "unit": "盒"})

items = call("GET", "/api/fridge")["items"]
print("食材保鲜期（按类型）:")
for i in items:
    days = (i["expire_at"] - time.time()) / 86400
    print(f"  {i['name']}: {days:.1f} 天")
