"""批量 OCR：扫描版 PDF + 江湖爆款 jpg → 文本（后台运行，可断点续跑）

输出：data/source_extracted/ocr_<名称>.txt（每页 <!-- 第N页 --> 标记）
进度：data/source_extracted/ocr_progress.json
"""
import json
import os
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from single_instance import acquire, release

import pymupdf
from rapidocr_onnxruntime import RapidOCR

if not acquire("ocr_sources"):
    sys.exit(0)

SRC = pathlib.Path(os.getenv("RECIPE_SOURCE_DIR", "data/source_raw"))   # 原書檔案，不隨倉庫分發
OUT = pathlib.Path(__file__).resolve().parents[2] / "data" / "source_extracted"
OUT.mkdir(parents=True, exist_ok=True)
PROGRESS = OUT / "ocr_progress.json"

# 需要 OCR 的扫描版 PDF（有文本层的已跳过）
SCAN_PDFS = [
    "DM中国百面.pdf", "DM经典川菜100款.pdf", "DM经典淮扬菜100款.pdf",
    "DM经典湘菜100款.pdf", "DM经典粤菜100款.pdf", "DM经典鲁菜100款.pdf",
    "中国四大烧烤.pdf", "包子馅饺子馅等配方.pdf", "君之书《跟着君之学烘焙》.pdf",
    "熟食卤菜宝典1.pdf", "熟食卤菜宝典2.pdf", "精品浇头臊子卤技术配方全套.pdf",
]


def load_progress() -> dict:
    if PROGRESS.exists():
        try:
            return json.loads(PROGRESS.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    return {}


def save_progress(p: dict) -> None:
    PROGRESS.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")


def ocr_image(ocr, img_bytes) -> str:
    """OCR 图片字节，返回文本"""
    result, _ = ocr(img_bytes)
    if not result:
        return ""
    return "\n".join(line[1] for line in result)


def ocr_pdf(ocr, pdf_path: pathlib.Path, progress_key: str) -> int:
    """OCR 整本 PDF，返回成功页数"""
    doc = pymupdf.open(str(pdf_path))
    total = len(doc)
    prog = load_progress()
    done_pages = prog.get(progress_key, {}).get("done_pages", 0)
    out_path = OUT / f"ocr_{pdf_path.stem}.txt"

    # 追加模式：续跑
    mode = "a" if done_pages > 0 else "w"
    f = open(out_path, mode, encoding="utf-8")
    try:
        for i in range(done_pages, total):
            try:
                pix = doc[i].get_pixmap(dpi=200)
                text = ocr_image(ocr, pix.tobytes("png"))
                f.write(f"<!-- 第{i + 1}页 -->\n{text}\n\n")
                f.flush()
            except Exception as e:
                f.write(f"<!-- 第{i + 1}页 OCR失败: {e} -->\n\n")
            done_pages = i + 1
            if (i + 1) % 5 == 0:
                prog[progress_key] = {"done_pages": done_pages, "total": total}
                save_progress(prog)
                print(f"  [{progress_key}] {done_pages}/{total} 页")
    finally:
        f.close()
    prog[progress_key] = {"done_pages": total, "total": total}
    save_progress(prog)
    return total


def main():
    ocr = RapidOCR()
    prog = load_progress()
    t_start = time.time()

    # 1. 扫描版 PDF
    for name in SCAN_PDFS:
        p = SRC / name
        if not p.exists():
            print(f"跳过(不存在): {name}")
            continue
        key = f"pdf:{name}"
        if key in prog and prog[key].get("done_pages") == prog[key].get("total"):
            print(f"已完成，跳过: {name}")
            continue
        print(f"开始 OCR: {name}")
        n = ocr_pdf(ocr, p, key)
        print(f"完成: {name} ({n} 页)")

    # 2. 江湖爆款 jpg
    jpg_dir = SRC / "江湖特色爆款88道"
    imgs = sorted(jpg_dir.glob("*.jpg"))
    out_jpg = OUT / "ocr_江湖特色爆款88道.txt"
    mode = "a" if prog.get("jpg", {}).get("done", 0) > 0 else "w"
    f = open(out_jpg, mode, encoding="utf-8")
    try:
        done = prog.get("jpg", {}).get("done", 0)
        for i in range(done, len(imgs)):
            try:
                text = ocr_image(ocr, imgs[i].read_bytes())
                f.write(f"<!-- 图{i + 1}: {imgs[i].name} -->\n{text}\n\n")
                f.flush()
            except Exception as e:
                f.write(f"<!-- 图{i + 1} OCR失败: {e} -->\n\n")
            done = i + 1
            if (i + 1) % 10 == 0:
                prog["jpg"] = {"done": done, "total": len(imgs)}
                save_progress(prog)
                print(f"  [jpg] {done}/{len(imgs)} 张")
    finally:
        f.close()
    prog["jpg"] = {"done": len(imgs), "total": len(imgs)}
    save_progress(prog)

    print(f"\n全部完成，耗时 {(time.time() - t_start) / 60:.1f} 分钟")
    print(f"输出目录: {OUT}")
    release("ocr_sources")


if __name__ == "__main__":
    main()
