"""直接推送（跳过建仓，fine-grained token 无建仓权限但可能有推送权限）"""
import subprocess
import sys

USER = "131huahua"
REPO = "cooking-agent"
tok = sys.argv[1].strip()

subprocess.run(["git", "remote", "remove", "origin"], capture_output=True)
subprocess.run(["git", "remote", "add", "origin", f"https://{USER}:{tok}@github.com/{USER}/{REPO}.git"], check=True)
for branch in ["main", "master"]:
    r = subprocess.run(["git", "push", "-u", "origin", branch], capture_output=True, text=True)
    if r.returncode == 0:
        print(f"✅ 推送成功 ({branch})")
        break
    else:
        err = r.stderr[-300:]
        print(f"⚠️ {branch}: {err}")
subprocess.run(["git", "remote", "set-url", "origin", f"https://github.com/{USER}/{REPO}.git"])
print(f"链接: https://github.com/{USER}/{REPO}")
