"""找出所有别名指向但营养表不存在的 canonical"""
import ast
import json
import sys
from pathlib import Path

# 提取 nutrition.py 的 ALIASES 字典
t = open("app/nutrition.py", encoding="utf-8").read()
tree = ast.parse(t)
aliases = {}
for node in ast.walk(tree):
    if isinstance(node, ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == "ALIASES" and isinstance(node.value, ast.Dict):
                for k, v in zip(node.value.keys, node.value.values):
                    if isinstance(k, ast.Constant) and isinstance(v, ast.Constant):
                        aliases[k.value] = v.value

data = json.loads(open("data/nutrition/food_nutrition.json", encoding="utf-8").read())
missing = {}
for k, v in aliases.items():
    if v not in data:
        missing.setdefault(v, []).append(k)

print(f"ALIASES 共 {len(aliases)} 条，指向不存在的 canonical {len(missing)} 个:")
for canon, keys in sorted(missing.items(), key=lambda x: -len(x[1])):
    print(f"  ❌ {canon} ← {keys[:6]}{'...' if len(keys) > 6 else ''}")
