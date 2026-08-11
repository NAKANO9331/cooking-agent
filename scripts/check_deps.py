"""检查依赖"""
import importlib

for m in ["langgraph", "chromadb", "fastembed", "langchain_openai", "langchain_community", "langchain_core"]:
    try:
        importlib.import_module(m)
        print(f"{m}: OK")
    except ImportError:
        print(f"{m}: MISSING")
