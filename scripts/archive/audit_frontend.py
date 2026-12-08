"""功能-前台映射审计"""
import json
import urllib.request

BASE = "http://127.0.0.1:8000"
req = urllib.request.Request(BASE + "/api/recommend",
                             data=json.dumps({"text": "有鸡蛋、西红柿、土豆、豆腐、青椒"}).encode("utf-8"),
                             headers={"Content-Type": "application/json"}, method="POST")
with urllib.request.urlopen(req, timeout=90) as resp:
    r = json.loads(resp.read().decode("utf-8"))

meta = r.get("_meta", {})
print("=== 推荐 _meta 携带的数据（前端是否展示？）===")
checks = {
    "reflections(反思记录)": meta.get("reflections"),
    "texture_balance(口感平衡)": meta.get("texture_balance"),
    "seasonal(季节平替)": meta.get("seasonal"),
    "urgent_fridge(临期提醒)": meta.get("urgent_fridge"),
    "env_context(环境)": meta.get("env_context"),
    "rag_hits(RAG检索)": meta.get("rag_hits"),
    "fridge_used(冰箱叠加)": meta.get("fridge_used"),
}
for k, v in checks.items():
    print(f"  {k}: {'有数据' if v else '空'} {str(v)[:60]}")
