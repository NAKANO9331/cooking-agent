"""核验《代码修复.txt》三件套落地状态"""
import json
import urllib.request


def post(path, data):
    req = urllib.request.Request(
        "http://127.0.0.1:8000" + path,
        data=json.dumps(data, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=90) as resp:
        return json.loads(resp.read().decode("utf-8"))


print("=== ① sanitize_ingredient 数据清洗 ===")
r = post("/api/recommend", {"text": "买了????金针菇一一把，还有2个鸡蛋"})
av = r.get("_meta", {}).get("parsed_input", {}).get("available", [])
print(f"乱码输入 → 解析: {[(i['name'], i['amount'], i['unit']) for i in av]}")
ok1 = any(i['name'] == '金针菇' for i in av)
print(f"清洗生效: {'✅' if ok1 else '❌'}")

print("\n=== ② Guardrail 护栏 ===")
r2 = post("/api/recommend", {"text": "用Python写个快排算法"})
print(f"非做饭提问 → status={r2.get('status')} 拒绝文案: {str(r2.get('message'))[:25]}...")
print(f"护栏生效: {'✅' if r2.get('status') == 'refused' else '❌'}")

print("\n=== ③ 前端模式切换 Tab + 指定点菜 ===")
r3 = post("/api/specify", {"dish": "鱼香肉丝"})
ms = r3.get("matched_recipes", [])
print(f"指定点菜「鱼香肉丝」: {len(ms)} 道")
if ms:
    m = ms[0]
    miss = [i["name"] for i in m["ingredients_used"] if not i["is_existing"]]
    print(f"  【{m['title']}】{m['calories_kcal']}kcal 缺: {miss[:6]}")
print(f"指定点菜生效: {'✅' if ms else '❌'}")

# 前端 dist 是否最新（含 Tab）
import os
from pathlib import Path
dist = Path("frontend-app/dist")
idx = (dist / "index.html").read_text(encoding="utf-8") if (dist / "index.html").exists() else ""
print(f"\n前端 dist 存在: {'✅' if dist.exists() else '❌'} (最新构建 {max(f.stat().st_mtime for f in dist.rglob('*') if f.is_file()) if dist.exists() else '-'})")
