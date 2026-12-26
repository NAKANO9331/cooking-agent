"""全量结构化批处理 v2：骨架文件（skel_*.txt）串行，--workers 3

顺序：菜系书 → 特色书 → 配方书（配方书格式不同，产出偏知识库）
"""
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.chdir(ROOT)

JOBS = [
    "skel_ocr_DM经典川菜100款.txt",
    "skel_ocr_DM经典淮扬菜100款.txt",
    "skel_ocr_DM经典粤菜100款.txt",
    "skel_ocr_DM经典鲁菜100款.txt",
    "skel_ocr_DM经典湘菜100款.txt",
    "skel_ocr_DM中国百面.txt",
    "skel_ocr_君之书《跟着君之学烘焙》.txt",
    "skel_ocr_熟食卤菜宝典1.txt",
    "skel_ocr_熟食卤菜宝典2.txt",
    "skel_ocr_中国四大烧烤.txt",
    "skel_ocr_包子馅饺子馅等配方.txt",
    "skel_ocr_精品浇头臊子卤技术配方全套.txt",
]

t_start = time.time()
for i, fname in enumerate(JOBS, 1):
    src = ROOT / "data" / "source_extracted" / fname
    if not src.exists():
        print(f"[{i}/{len(JOBS)}] ⚠️ 缺失，跳过: {fname}")
        continue
    print(f"\n===== [{i}/{len(JOBS)}] {fname} =====", flush=True)
    t0 = time.time()
    r = subprocess.run([sys.executable, "scripts/data/structurize.py", fname, "--workers", "3"],
                       cwd=ROOT, timeout=7200)
    dt = (time.time() - t0) / 60
    status = "✅" if r.returncode == 0 else f"⚠️ rc={r.returncode}"
    print(f"[{i}/{len(JOBS)}] {fname} {status} 耗时 {dt:.1f} 分钟", flush=True)

print(f"\n全部完成，总耗时 {(time.time() - t_start) / 60:.1f} 分钟")
