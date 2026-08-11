"""检查 git 仓库大小问题"""
import subprocess

# 1. 被跟踪文件数
out = subprocess.run(["git", "ls-files"], capture_output=True, text=True).stdout
files = out.splitlines()
print(f"被跟踪文件数: {len(files)}")

# 2. node_modules / dist 检查
nm = [f for f in files if "node_modules" in f]
dist = [f for f in files if "/dist/" in f]
print(f"node_modules 被跟踪: {len(nm)} 个")
print(f"dist 被跟踪: {len(dist)} 个")

# 3. 大文件 Top 10
import os
sizes = []
for f in files:
    try:
        sizes.append((os.path.getsize(f), f))
    except OSError:
        pass
sizes.sort(reverse=True)
print("\n最大 10 个文件:")
for s, f in sizes[:10]:
    print(f"  {s/1024/1024:.1f}MB  {f}")

# 4. 总量
total = sum(s for s, _ in sizes)
print(f"\n总大小: {total/1024/1024:.1f}MB")
