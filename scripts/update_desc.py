"""从 git 凭据管理器读缓存凭据，更新 GitHub 仓库描述"""
import json
import re
import subprocess
import urllib.request

# 从 git credential 缓存读取（push 时 GCM 存过）
cred = subprocess.run(
    ["git", "credential", "fill"],
    input="protocol=https\nhost=github.com\n\n",
    capture_output=True, text=True).stdout
m = re.search(r"password=(\S+)", cred)
if not m:
    print("❌ 无法从凭据管理器读取 token")
    raise SystemExit(1)
tok = m.group(1).strip()
print(f"✅ 读取凭据（长度 {len(tok)}）")

DESC = "家庭智能美食与健康管家 🍳 消库存推荐 / 冰箱智能管理 / 拍照识食材 / 备菜流水线 / 伙食账本 — FastAPI + React + LangGraph + RAG"

req = urllib.request.Request(
    "https://api.github.com/repos/131huahua/cooking-agent",
    data=json.dumps({"description": DESC,
                     "topics": ["fastapi", "react", "langgraph", "rag", "chromadb",
                                "cooking", "recipe", "llm", "vision", "tailwindcss"]}).encode("utf-8"),
    headers={"Authorization": f"Bearer {tok}",
             "Accept": "application/vnd.github+json",
             "Content-Type": "application/json",
             "User-Agent": "cooking-agent"},
    method="PATCH")
try:
    with urllib.request.urlopen(req, timeout=30) as resp:
        r = json.loads(resp.read().decode())
        print(f"✅ 描述已更新: {r.get('description')}")
        print(f"Topics: {r.get('topics')}")
except urllib.error.HTTPError as e:
    print(f"❌ 更新失败: {e.code} {e.read().decode()[:200]}")
