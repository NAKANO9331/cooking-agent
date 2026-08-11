"""对照测试：跑批的 blocks[0:4] 单线程识别率"""
import sys
from pathlib import Path

sys.path.insert(0, ".")
from scripts.structurize import STRUCT_PROMPT, extract_json, split_blocks

t = Path("data/source_extracted/ocr_DM经典川菜100款.txt").read_text(encoding="utf-8")
blocks = split_blocks(t)
print(f"split_blocks 后 {len(blocks)} 块")
for i, b in enumerate(blocks[:4]):
    print(f"  块{i}: {len(b)}字符 含'制作':{'制作' in b} 预览:{b.strip()[:50].replace(chr(10),'/')}")

from app.engine import get_llm
llm = get_llm()
batch_text = "\n\n---\n\n".join(blocks[:4])
resp = llm.invoke([("system", STRUCT_PROMPT), ("human", f"【菜谱文本】\n{batch_text}")])
content = resp.content if hasattr(resp, "content") else str(resp)
print(f"\n输出长度: {len(content)}")
parsed = extract_json(content)
if parsed:
    print(f"解析 {len(parsed)} 条:")
    for p in parsed:
        print(f"  type={p.get('type')} title={p.get('title')}")
else:
    print("❌ 解析失败")
    print("输出预览:", content[:300].replace("\n", " / "))
