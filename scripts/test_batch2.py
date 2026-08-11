"""测试：BATCH_SIZE=2（双块/批）LLM 识别率 vs 单块"""
import re
import sys
from pathlib import Path

sys.path.insert(0, ".")
from scripts.structurize import STRUCT_PROMPT, extract_json, split_blocks

t = Path("data/source_extracted/skel_ocr_DM经典川菜100款.txt").read_text(encoding="utf-8")
blocks = split_blocks(t)
test_blocks = blocks[30:38]

from app.engine import get_llm
llm = get_llm()

print("=== 双块/批（4 批）===")
for i in range(0, len(test_blocks), 2):
    batch = "\n\n---\n\n".join(test_blocks[i:i + 2])
    resp = llm.invoke([("system", STRUCT_PROMPT), ("human", f"【菜谱文本】\n{batch}")])
    content = resp.content if hasattr(resp, "content") else str(resp)
    parsed = extract_json(content)
    if parsed:
        titles = [f"{p.get('type')}:{p.get('title')}" for p in parsed]
        print(f"  批{i//2}: {len(parsed)} 条 → {titles}")
    else:
        print(f"  批{i//2}: ❌ 解析失败 ({len(content)}字)")
