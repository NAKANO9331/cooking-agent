"""RAG 检索单独验证"""
import json
import urllib.request
from urllib.parse import quote

BASE = "http://127.0.0.1:8000"
for q in ["想吃下饭的酸辣菜", "红烧肉", "没有老抽怎么办"]:
    with urllib.request.urlopen(BASE + "/api/rag/search?q=" + quote(q) + "&k=3", timeout=120) as resp:
        r = json.loads(resp.read().decode("utf-8"))
    print(f"「{q}」:")
    for h in r.get("results", []):
        print(f"  [{h['type']}] {h['title']}")
