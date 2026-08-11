"""RAG 检索质量测试（中文模型）"""
import sys
sys.path.insert(0, ".")
from app import rag

print("建索引...")
r = rag.build_index()
print(f"索引: {r}")

print("\n=== 检索「没有老抽怎么办」===")
for h in rag.search("没有老抽怎么办", k=4):
    print(f"  [{h['type']}] {h['title']}: {h['content'][:70]}")

print("\n=== 检索「红烧肉 家常做法」===")
for h in rag.search("红烧肉 家常做法", k=4):
    print(f"  [{h['type']}] {h['title']}: {h['content'][:70]}")

print("\n=== 检索「刀工 切丝技巧」===")
for h in rag.search("刀工 切丝技巧", k=3):
    print(f"  [{h['type']}] {h['title']}: {h['content'][:70]}")

print("\n=== 代换查询 ===")
print(rag.suggest_substitutions(["老抽", "料酒", "高汤"]))
