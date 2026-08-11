"""RAG 知识库：菜谱 + 代换字典 + 厨艺知识 向量化混合检索

- embedding: fastembed BGE-small-zh-v1.5（本地 ONNX，无需 API key）
- 存储: ChromaDB（data/chroma_db，持久化）
- 三库合一：recipes / substitutions / knowledge
"""
import json
import os
from pathlib import Path

# 中文 embedding 模型走 hf-mirror（直连 hf.co 超时）
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

ROOT = Path(__file__).resolve().parent.parent
CHROMA_DIR = ROOT / "data" / "chroma_db"

_embedding = None
_collection = None
_client = None


class _FastEmbedZH:
    """中文 embedding：BAAI/bge-small-zh-v1.5（512 维，本地 ONNX 缓存）"""
    name = "fastembed-bge-small-zh"
    _model = None

    def _ensure(self):
        if _FastEmbedZH._model is None:
            from fastembed import TextEmbedding
            _FastEmbedZH._model = TextEmbedding(
                "BAAI/bge-small-zh-v1.5", cache_dir=str(ROOT / "data" / "models"))
        return _FastEmbedZH._model

    def __call__(self, input):
        return [list(map(float, e)) for e in self._ensure().embed(list(input))]

    def embed_documents(self, input):
        return self(input)

    def embed_query(self, input):
        # chroma 传 list[str]，直接 embed 取第一条
        return self(input)[0]


def _get_embedding():
    global _embedding
    if _embedding is None:
        _embedding = _FastEmbedZH()
    return _embedding


def _get_collection():
    global _collection, _client
    if _collection is None:
        import chromadb
        _client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        try:
            _collection = _client.get_collection("recipes_rag")
        except Exception:
            _collection = _client.create_collection(
                "recipes_rag", metadata={"hnsw:space": "cosine"})
    return _collection


def _reset_collection():
    """删除旧 collection（embedding 维度变化时重建）"""
    global _collection, _client
    import chromadb
    _client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    try:
        _client.delete_collection("recipes_rag")
    except Exception:
        pass
    _collection = _client.create_collection(
        "recipes_rag", metadata={"hnsw:space": "cosine"})
    return _collection


def _embed_texts(texts: list[str]) -> list[list[float]]:
    """手动 embedding（绕开 chroma 接口，避免类型坑）"""
    return _get_embedding()(texts)


def _load_substitutions() -> dict:
    p = ROOT / "data" / "substitutions.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {}


def build_index() -> dict:
    """全量重建索引：菜谱 + 代换字典 + 厨艺知识（embedding 维度变化时自动重建）"""
    col = _reset_collection()
    # 清空重建
    try:
        col.delete(where={"_type": {"$ne": "none"}})
    except Exception:
        pass
    ids, docs, metas = [], [], []

    # 1. 菜谱
    for f in sorted((ROOT / "data" / "recipes").glob("recipe_*.json")):
        try:
            r = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        ing = "、".join(f"{i['name']}{i.get('amount','')}{i.get('unit','')}" for i in r.get("ingredients", [])[:8])
        doc = f"菜谱：{r.get('title','')}。特色：{r.get('description','')}。食材：{ing}。" \
              f"做法：{' '.join(s.get('instruction','') for s in r.get('steps',[])[:3])}"
        ids.append(f"r_{r['id']}")
        docs.append(doc)
        metas.append({"_type": "recipe", "title": r.get("title", ""), "id": r.get("id", "")})

    # 2. 代换字典
    for name, info in _load_substitutions().items():
        subs = "、".join(info.get("substitutes", []))
        doc = f"代换：没有{name}时，可以用{subs}代替。{info.get('note','')}"
        ids.append(f"s_{name}")
        docs.append(doc)
        metas.append({"_type": "substitution", "title": name, "substitutes": subs})

    # 3. 厨艺知识
    kdir = ROOT / "data" / "kitchen_knowledge"
    for f in sorted(kdir.glob("*.json")):
        try:
            k = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        doc = f"技巧：{k.get('title','')}。{k.get('content','')[:200]}"
        ids.append(f"k_{f.stem}")
        docs.append(doc)
        metas.append({"_type": "knowledge", "title": k.get("title", "")})

    if ids:
        # 手动算 embedding 批量写入
        embeddings = _embed_texts(docs)
        col.add(ids=ids, documents=docs, metadatas=metas, embeddings=embeddings)
    return {"recipes": len(list((ROOT / "data" / "recipes").glob("*.json"))),
            "substitutions": len(_load_substitutions()),
            "knowledge": len(list(kdir.glob("*.json"))),
            "total": len(ids)}


def search(query: str, k: int = 5, type_filter: str | None = None) -> list[dict]:
    """向量检索（可按 _type 过滤：recipe/substitution/knowledge）"""
    if not query or not query.strip():
        return []
    col = _get_collection()
    where = {"_type": type_filter} if type_filter else None
    try:
        qemb = _embed_texts([query])[0]
        res = col.query(query_embeddings=[qemb], n_results=k, where=where)
    except Exception:
        return []
    out = []
    if res and res.get("documents") and res["documents"][0]:
        for i, doc in enumerate(res["documents"][0]):
            meta = res["metadatas"][0][i] if res.get("metadatas") else {}
            out.append({"content": doc, "type": meta.get("_type", ""),
                        "title": meta.get("title", ""), "score": res["distances"][0][i] if res.get("distances") else None})
    return out


def get_substitution(name: str) -> dict | None:
    """精确查代换字典"""
    return _load_substitutions().get(name)


def suggest_substitutions(missing_names: list[str]) -> list[dict]:
    """给缺失食材批量找替代方案"""
    subs = _load_substitutions()
    out = []
    for n in missing_names:
        # 精确
        if n in subs:
            out.append({"name": n, **subs[n]})
        else:
            # 模糊（搜索）
            hits = search(f"没有{n} 用什么代替", k=1, type_filter="substitution")
            if hits:
                out.append({"name": n, "hint": hits[0]["content"]})
    return out


if __name__ == "__main__":
    print("开始建索引...")
    r = build_index()
    print(f"索引完成: {r}")
    print("\n检索测试「没有老抽怎么办」:")
    for h in search("没有老抽怎么办", k=3):
        print(f"  [{h['type']}] {h['title']}: {h['content'][:60]}")
    print("\n检索测试「红烧肉」:")
    for h in search("红烧肉 家常做法", k=3):
        print(f"  [{h['type']}] {h['title']}: {h['content'][:60]}")
