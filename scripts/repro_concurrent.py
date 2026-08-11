"""复现：structurize 并发 _make_llm vs 单线程 get_llm 输出对比"""
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, ".")
from scripts.structurize import STRUCT_PROMPT, extract_json, split_blocks

t = Path("data/source_extracted/skel_ocr_DM经典川菜100款.txt").read_text(encoding="utf-8")
blocks = split_blocks(t)
test_blocks = blocks[30:38]  # 8 个菜谱块（含鸡杂）

print("=== 单线程（engine.get_llm）处理 2 块 ===")
from app.engine import get_llm
llm = get_llm()
for b in test_blocks[:2]:
    resp = llm.invoke([("system", STRUCT_PROMPT), ("human", f"【菜谱文本】\n{b}")])
    content = resp.content if hasattr(resp, "content") else str(resp)
    parsed = extract_json(content)
    n = len(parsed) if parsed else 0
    print(f"  块{len(b)}字 → {n} 条")

print("\n=== 并发（structurize _make_llm, workers=2）处理 8 块 ===")
import scripts.structurize as S
from dotenv import load_dotenv
import os
load_dotenv(Path(".").resolve() / ".env")


def _make():
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(
        model=os.getenv("CHAT_MODEL", "deepseek-chat"),
        api_key=os.getenv("CHAT_API_KEY", ""),
        base_url=os.getenv("CHAT_BASE_URL", "https://api.deepseek.com/v1"),
        temperature=0.2, max_tokens=8000, timeout=180,
    )


def _call(b):
    l = _make()
    resp = l.invoke([("system", STRUCT_PROMPT), ("human", f"【菜谱文本】\n{b}")])
    content = resp.content if hasattr(resp, "content") else str(resp)
    parsed = extract_json(content)
    return len(b), (len(parsed) if parsed else 0), content[:80].replace("\n", "|")

with ThreadPoolExecutor(max_workers=2) as pool:
    for size, n, prev in pool.map(_call, test_blocks):
        print(f"  块{size}字 → {n} 条 | 预览: {prev}")
