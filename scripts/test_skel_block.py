"""测试：骨架块单块识别率（用 engine 的 get_llm，与 structurize 对比）"""
import re
import sys
from pathlib import Path

sys.path.insert(0, ".")
from scripts.structurize import STRUCT_PROMPT, extract_json, split_blocks

t = Path("data/source_extracted/skel_ocr_DM经典川菜100款.txt").read_text(encoding="utf-8")
blocks = split_blocks(t)
print(f"共 {len(blocks)} 块")

# 找含鸡杂的块
target = None
for i, b in enumerate(blocks):
    if "鸡杂" in b or "鸡胗" in b:
        target = (i, b)
        break
if not target:
    print("未找到鸡杂块")
    sys.exit(0)
i, block = target
print(f"块 {i}（{len(block)} 字符）:")
print(block[:300].replace("\n", "|"))

from app.engine import get_llm
llm = get_llm()
resp = llm.invoke([("system", STRUCT_PROMPT), ("human", f"【菜谱文本】\n{block}")])
content = resp.content if hasattr(resp, "content") else str(resp)
print(f"\n输出长度: {len(content)}")
parsed = extract_json(content)
if parsed:
    print(f"解析 {len(parsed)} 条:")
    for p in parsed:
        print(f"  type={p.get('type')} title={p.get('title')} 食材{len(p.get('ingredients', []))} 步骤{len(p.get('steps', []))}")
else:
    print("❌ 解析失败")
    print("输出预览:", content[:400].replace("\n", " / "))
