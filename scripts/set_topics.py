"""设置仓库 topics"""
import json
import re
import subprocess
import urllib.request

cred = subprocess.run(
    ["git", "credential", "fill"],
    input="protocol=https\nhost=github.com\n\n",
    capture_output=True, text=True).stdout
m = re.search(r"password=(\S+)", cred)
tok = m.group(1).strip() if m else ""

topics = ["fastapi", "react", "langgraph", "rag", "chromadb",
          "cooking", "recipe", "llm", "vision", "tailwindcss", "sqlite"]
req = urllib.request.Request(
    "https://api.github.com/repos/131huahua/cooking-agent/topics",
    data=json.dumps({"names": topics}).encode("utf-8"),
    headers={"Authorization": f"Bearer {tok}",
             "Accept": "application/vnd.github+json",
             "Content-Type": "application/json",
             "User-Agent": "cooking-agent"},
    method="PUT")
try:
    with urllib.request.urlopen(req, timeout=30) as resp:
        r = json.loads(resp.read().decode())
        print(f"✅ Topics 已设置: {r.get('names')}")
except urllib.error.HTTPError as e:
    print(f"❌ {e.code} {e.read().decode()[:200]}")
