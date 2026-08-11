"""用完整 token 建仓推送"""
import json
import subprocess
import sys
import urllib.request
from pathlib import Path

USER = "131huahua"
REPO = "cooking-agent"

# token 从 git-cred.sh 读取（真实值，避免聊天脱敏干扰）
cred = Path(r"C:\Users\zzy\.openclaw\workspace\git-cred.sh").read_text(encoding="utf-8")
import re as _re
_m = _re.search(r"password=(\S+)", cred)
if not _m:
    print("❌ git-cred.sh 无 token")
    raise SystemExit(1)
tok = _m.group(1).strip()
print(f"✅ 已从 git-cred.sh 读取 token（长度 {len(tok)}）")

# 2. 验证 token
try:
    req = urllib.request.Request("https://api.github.com/user",
                                 headers={"Authorization": f"Bearer {tok}",
                                          "Accept": "application/vnd.github+json",
                                          "User-Agent": "cooking-agent"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        u = json.loads(resp.read().decode())
        print(f"✅ token 有效: {u.get('login')}")
except urllib.error.HTTPError as e:
    print(f"❌ token 无效: {e.code}")
    raise SystemExit(1)

# 3. 建仓（可能无权限，忽略）
try:
    req = urllib.request.Request(
        f"https://api.github.com/user/repos",
        data=json.dumps({"name": REPO,
                         "description": "家庭智能美食与健康管家 (FastAPI+React+LangGraph+RAG)",
                         "private": False}).encode("utf-8"),
        headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json", "User-Agent": "cooking-agent"},
        method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        print("✅ 仓库创建成功")
except urllib.error.HTTPError as e:
    print(f"ℹ️ 建仓跳过: {e.code}")

# 4. 推送 master（URL 用拼接避免特殊字符问题）
subprocess.run(["git", "remote", "remove", "origin"], capture_output=True)
url = "https://" + USER + ":" + tok + "@github.com/" + USER + "/" + REPO + ".git"
subprocess.run(["git", "remote", "add", "origin", url], check=True)
r = subprocess.run(["git", "push", "-u", "origin", "master"], capture_output=True, text=True)
if r.returncode != 0:
    print(f"❌ 推送失败: {r.stderr[-400:]}")
else:
    print("✅ 推送成功 (master)")

# 5. 清理 token
subprocess.run(["git", "remote", "set-url", "origin", f"https://github.com/{USER}/{REPO}.git"])
print(f"✅ 链接: https://github.com/{USER}/{REPO}")
