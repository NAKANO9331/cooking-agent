"""测试：4 块批 vs 单块 的识别率对比"""
import re
import sys
from pathlib import Path

sys.path.insert(0, ".")
from scripts.structurize import STRUCT_PROMPT, extract_json

t = Path("data/source_extracted/ocr_DM经典川菜100款.txt").read_text(encoding="utf-8")
blocks = re.split(r"<!-- 第\d+页 -->", t)
# 取 4 个连续含"制作"的块（52 附近）
cands = [b for b in blocks if "制作" in b and len(b) > 20]
batch = cands[50:54]
print(f"4 块批（每块 {[len(b) for b in batch]} 字符）")

from app.engine import get_llm
llm = get_llm()
batch_text = "\n\n---\n\n".join(batch)
resp = llm.invoke([("system", STRUCT_PROMPT), ("human", f"【菜谱文本】\n{batch_text}")])
content = resp.content if hasattr(resp, "content") else str(resp)
print(f"输出长度: {len(content)}")
parsed = extract_json(content)
if parsed:
    print(f"解析 {len(parsed)} 条:")
    for p in parsed:
        print(f"  type={p.get('type')} title={p.get('title')} 食材{len(p.get('ingredients', []))} 步骤{len(p.get('steps', []))}")
else:
    print("❌ 解析失败")
    print("输出预览:", content[:200].replace("\n", " / "))
