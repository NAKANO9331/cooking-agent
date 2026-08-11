"""第二阶段全链路 HTTP 验证"""
import json
import urllib.request

BASE = "http://127.0.0.1:8000"


def post(path, data):
    req = urllib.request.Request(BASE + path, data=json.dumps(data, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get(path):
    from urllib.parse import quote
    with urllib.request.urlopen(BASE + quote(path, safe="/?=&:"), timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


print("=== 1. LangGraph 状态机推荐（含反思）===")
r = post("/api/recommend", {"text": "冰箱里有鸡蛋、豆腐、菠菜"})
print(f"推荐: {[m['title'] for m in r.get('matched_recipes', [])]}")
meta = r.get("_meta", {})
print(f"反思: {meta.get('reflections', [])}")
print(f"环境: 时段={meta.get('env_context', {}).get('time', {}).get('period')} 快餐提示={meta.get('env_context', {}).get('quick_hint')}")

print("\n=== 2. RAG 语义检索 ===")
r2 = get("/api/rag/search?q=想吃下饭的酸辣菜&k=3")
for h in r2.get("results", []):
    print(f"  [{h['type']}] {h['title']}")

print("\n=== 3. 代换查询 ===")
r3 = get("/api/substitutions?name=老抽")
print(f"老抽 → {r3.get('substitutes')}")

print("\n=== 4. 备菜流水线 ===")
recs = [m for m in r.get("matched_recipes", [])][:2]
r4 = post("/api/prep-checklist", {"recipes": recs})
cl = r4.get("checklist", {})
print(f"备菜任务: {cl.get('total_tasks')} 项")
for g in cl.get("groups", []):
    print(f"  {g['name']}: {len(g['items'])} 项")
mt = r4.get("master_timeline", {})
print(f"Master Timeline: {mt.get('strategy', '')}")

print("\n=== 5. 环境上下文 ===")
r5 = get("/api/env/context")
print(f"时间: {r5.get('time', {}).get('hint')}")

print("\n=== 6. 护栏（状态机内）===")
r6 = post("/api/recommend", {"text": "1+1等于几"})
print(f"status={r6.get('status')}")
