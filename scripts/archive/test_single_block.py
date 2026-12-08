"""测试：单块菜谱页 LLM 识别率"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, ".")
from scripts.structurize import STRUCT_PROMPT, extract_json

t = Path("data/source_extracted/ocr_DM经典川菜100款.txt").read_text(encoding="utf-8")
blocks = re.split(r"<!-- 第\d+页 -->", t)
# 块 52 = 泡椒鸡杂菜谱页
target = blocks[52]
print(f"块 52 长度: {len(target)} 字符")
print("内容预览:", target.strip()[:200].replace("\n", " / "))

from app.engine import get_llm
llm = get_llm()
resp = llm.invoke([("system", STRUCT_PROMPT), ("human", f"【菜谱文本】\n{target}")])
content = resp.content if hasattr(resp, "content") else str(resp)
print(f"\nLLM 输出长度: {len(content)}")
print("输出预览:", content[:300].replace("\n", " / "))
parsed = extract_json(content)
if parsed:
    print(f"\n✅ 解析成功: {len(parsed)} 条")
    for p in parsed:
        print(f"  type={p.get('type')} title={p.get('title')} 食材{len(p.get('ingredients', []))} 步骤{len(p.get('steps', []))}")
else:
    print("\n❌ JSON 解析失败")
