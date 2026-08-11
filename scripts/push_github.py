"""创建 GitHub 仓库并推送（凭据从 git-cred.sh 读取，不打印）"""
import json
import re
import subprocess
import urllib.request
from pathlib import Path

# 读 PAT（不打印）
cred = Path(r"C:\Users\zzy\.openclaw\workspace\git-cred.sh").read_text(encoding="utf-8")
m = re.search(r"([ghp_][A-Za-z0-9]{20,})", cred)
if not m:
    print("❌ 未找到 PAT")
    raise SystemExit(1)
token = m.group(1)
user = "ziyizhang"

# 1. 创建仓库（已存在则忽略）
req = urllib.request.Request(
    "https://api.github.com/user/repos",
    data=json.dumps({"name": "cooking-agent",
                     "description": "家庭智能美食与健康管家：消库存推荐/冰箱管理/拍照识食材/备菜流水线/伙食账本 (FastAPI+React+LangGraph+RAG)",
                     "private": False}).encode("utf-8"),
    headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
             "Content-Type": "application/json", "User-Agent": "cooking-agent"},
    method="POST")
try:
    with urllib.request.urlopen(req, timeout=30) as resp:
        print("✅ 仓库创建成功:", json.loads(resp.read().decode())["full_name"])
except urllib.error.HTTPError as e:
    body = e.read().decode()
    if "already exists" in body or e.code == 422:
        print("ℹ️ 仓库已存在，直接推送")
    else:
        print(f"❌ 创建失败: {e.code} {body[:200]}")
        raise SystemExit(1)

# 2. 配置 remote + push（PAT 嵌入 URL，不打印）
remote = f"https://{user}:{token}@github.com/{user}/cooking-agent.git"
subprocess.run(["git", "remote", "remove", "origin"], capture_output=True)
subprocess.run(["git", "remote", "add", "origin", remote], check=True)
r = subprocess.run(["git", "push", "-u", "origin", "main"], capture_output=True, text=True)
if r.returncode != 0:
    print(f"push 输出: {r.stdout[-500:]}\n{r.stderr[-500:]}")
else:
    print("✅ 推送成功（main 分支）")
# 清理 remote 中的 token（避免留在 .git/config）
subprocess.run(["git", "remote", "set-url", "origin", f"https://github.com/{user}/cooking-agent.git"])
print("✅ remote 已清理 token，保留 https://github.com/ziyizhang/cooking-agent.git")
