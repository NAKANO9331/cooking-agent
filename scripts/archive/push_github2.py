"""用新 PAT 建仓推送（131huahua/cooking-agent）"""
import json
import re
import subprocess
import urllib.request
from pathlib import Path

USER = "131huahua"
REPO = "cooking-agent"

# 更新 git-cred.sh（读命令行参数传入的新 token，不硬编码）
import sys
tok = sys.argv[1].strip()
cred = Path(r"C:\Users\zzy\.openclaw\workspace\git-cred.sh")
cred.write_text(f'#!/bin/bash\necho "password={tok}"\n', encoding="utf-8")
print("✅ git-cred.sh 已更新")

# 1. 建仓
req = urllib.request.Request(
    f"https://api.github.com/user/repos",
    data=json.dumps({"name": REPO,
                     "description": "家庭智能美食与健康管家：消库存推荐/冰箱管理/拍照识食材/备菜流水线/伙食账本 (FastAPI+React+LangGraph+RAG)",
                     "private": False}).encode("utf-8"),
    headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json",
             "Content-Type": "application/json", "User-Agent": "cooking-agent"},
    method="POST")
try:
    with urllib.request.urlopen(req, timeout=30) as resp:
        print("✅ 仓库创建成功")
except urllib.error.HTTPError as e:
    body = e.read().decode()
    if e.code == 422 and "already exists" in body:
        print("ℹ️ 仓库已存在")
    else:
        print(f"❌ 创建失败: {e.code} {body[:150]}")
        raise SystemExit(1)

# 2. push
subprocess.run(["git", "remote", "remove", "origin"], capture_output=True)
subprocess.run(["git", "remote", "add", "origin", f"https://{USER}:{tok}@github.com/{USER}/{REPO}.git"], check=True)
r = subprocess.run(["git", "push", "-u", "origin", "main"], capture_output=True, text=True)
if r.returncode != 0:
    print(f"⚠️ main 推送失败: {r.stderr[-400:]}")
    # 试 master
    r2 = subprocess.run(["git", "push", "-u", "origin", "master"], capture_output=True, text=True)
    print(f"master 推送: {'✅' if r2.returncode == 0 else '❌ ' + r2.stderr[-300:]}")
else:
    print("✅ 推送成功 (main)")

# 3. 清理 token
subprocess.run(["git", "remote", "set-url", "origin", f"https://github.com/{USER}/{REPO}.git"])
print(f"✅ 链接: https://github.com/{USER}/{REPO}")
