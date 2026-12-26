"""安全检查：data 跟踪情况 + 密钥扫描"""
import re
import subprocess
from pathlib import Path

ROOT = Path(".")

# 1. data/ 跟踪情况
out = subprocess.run(["git", "ls-files", "data/"], capture_output=True, text=True).stdout
files = [f for f in out.splitlines() if f]
print(f"data/ 被跟踪 {len(files)} 个文件:")
for f in files[:20]:
    print(f"  {f}")
print("...")
# source_extracted 检查
src = [f for f in files if "source_extracted" in f]
print(f"\nsource_extracted 被跟踪: {len(src)} 个")
if src:
    for f in src[:5]:
        print(f"  {f}")

# 2. 密钥扫描
print("\n=== 密钥扫描 ===")
patterns = [
    re.compile(r"sk-[A-Za-z0-9]{10,}"),
    re.compile(r"api_key\s*=\s*['\"][A-Za-z0-9]{16,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9]{16,}"),
    re.compile(r"password\s*=\s*['\"][^'\"]{6,}"),
    re.compile(r"token\s*=\s*['\"][A-Za-z0-9]{16,}"),
]
hits = []
for f in list(Path("app").glob("*.py")) + list(Path("scripts").glob("*.py")):
    try:
        text = f.read_text(encoding="utf-8")
    except Exception:
        continue
    for p in patterns:
        for m in p.finditer(text):
            hits.append((f.name, m.group(0)[:20]))
for name, val in hits[:10]:
    print(f"  ⚠️ {name}: {val}...")
print(f"  共 {len(hits)} 处匹配" if hits else "  ✅ 无硬编码密钥")

# 3. 检查 .env 是否被跟踪
env_tracked = subprocess.run(["git", "ls-files", ".env"], capture_output=True, text=True).stdout.strip()
print(f"\n.env 被跟踪: {'⚠️ 是！' if env_tracked else '否（安全）'}")
