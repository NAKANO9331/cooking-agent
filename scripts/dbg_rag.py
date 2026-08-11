"""调试 RAG search 异常"""
import sys
import traceback
sys.path.insert(0, ".")
from app import rag

col = rag._get_collection()
print(f"collection: {col.name}, count: {col.count()}")
try:
    res = col.query(query_texts=["没有老抽怎么办"], n_results=3)
    print("query OK:", res.get("documents"))
except Exception:
    traceback.print_exc()
