"""同进程：build → count → query 调试"""
import sys
import traceback
sys.path.insert(0, ".")
from app import rag

rag.build_index()
col = rag._get_collection()
print(f"count: {col.count()}")

try:
    res = col.query(query_texts=["没有老抽怎么办"], n_results=3)
    docs = res.get("documents") or [[]]
    print("query OK:", len(docs[0]), "条")
    for d in docs[0][:3]:
        print("  ", d[:60])
except Exception:
    traceback.print_exc()
