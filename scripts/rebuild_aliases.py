"""重建 ALIASES：去重 + 优先保留指向营养表存在条目的定义"""
import ast
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, ".")
from app import nutrition

NUT_PATH = Path("data/nutrition/food_nutrition.json")
data = json.loads(NUT_PATH.read_text(encoding="utf-8"))
NUT_PY = Path("app/nutrition.py")

# 解析当前 ALIASES 所有定义（保持出现顺序）
t = NUT_PY.read_text(encoding="utf-8")
tree = ast.parse(t)
defs = []  # [(key, value)]
for node in ast.walk(tree):
    if isinstance(node, ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == "ALIASES" and isinstance(node.value, ast.Dict):
                for k, v in zip(node.value.keys, node.value.values):
                    if isinstance(k, ast.Constant) and isinstance(v, ast.Constant):
                        defs.append((k.value, v.value))

# 按出现顺序，重复键保留：指向存在条目的优先；否则保留最后一次
best = {}
for key, val in defs:
    if key in best:
        old_val = best[key]
        old_ok = old_val in data or old_val == key and key in data
        new_ok = val in data or val == key and key in data
        if new_ok and not old_ok:
            best[key] = val  # 新定义指向存在条目，替换
        elif new_ok == old_ok:
            best[key] = val  # 同样可用，保留后者（更晚的定义）
        # 新定义不可用而旧可用 → 保留旧的
    else:
        best[key] = val

# 仍指向不存在的 canonical 的键：改为自映射（避免错误链）
missing = {v for v in best.values() if v not in data}
for key in list(best):
    if best[key] in missing:
        # 尝试：该 canonical 有别名吗？否则自映射（lookup 会子串兜底）
        best[key] = key if key in data else best[key]

# 生成新的 ALIASES 块
lines = ["ALIASES = {"]
for key in sorted(best.keys()):
    lines.append(f'    "{key}": "{best[key]}",')
lines.append("}")

# 替换文件中的 ALIASES 字典（从 'ALIASES = {' 到对应的 '}'）
pattern = re.compile(r"ALIASES = \{(?:[^{}]*\{[^{}]*\}[^{}]*)*[^{}]*\}", re.S)
new_aliases_block = "\n".join(lines)
if pattern.search(t):
    t = pattern.sub(new_aliases_block, t, count=1)
    NUT_PY.write_text(t, encoding="utf-8", newline="\n")
    print(f"ALIASES 重建完成：{len(best)} 条（原 {len(defs)} 条定义去重）")
else:
    print("⚠️ 未找到 ALIASES 块")

# 验证
sys.path.insert(0, ".")
import importlib
importlib.reload(nutrition)
bad = 0
for key, val in best.items():
    if val not in data and key not in data:
        bad += 1
print(f"仍指向不存在条目的别名: {bad} 条")
for n in ["回鱼", "藤椒油", "香茅草", "干红辣椒段", "芥菜", "猪后腿二刀肉", "小黄花"]:
    print(f"  lookup({n}) = {nutrition.lookup(n)}")
