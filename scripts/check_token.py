"""检查并测试 git-cred.sh 中的凭据（不打印值）"""
import json
import re
import urllib.request
from pathlib import Path

cred = Path(r"C:\Users\zzy\.openclaw\workspace\git-cred.sh").read_text(encoding="utf-8")
# 提取 password= 后面的值
m = re.search(r'password=(\S+)', cred)
if not m:
    print("❌ 无 password 字段")
    raise SystemExit(1)
tok = m.group(1).strip()
print(f"凭据长度: {len(tok)}, 前缀: {tok[:4]}***")

# 测试有效性
try:
    req = urllib.request.Request("https://api.github.com/user",
                                 headers={"Authorization": f"Bearer {tok}",
                                          "Accept": "application/vnd.github+json",
                                          "User-Agent": "cooking-agent"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        u = json.loads(resp.read().decode())
        print(f"✅ 凭据有效: {u.get('login')} ({(u.get('public_repos') or 0)} 个公开仓库)")
except urllib.error.HTTPError as e:
    print(f"❌ 凭据无效: {e.code} {e.read().decode()[:100]}")
