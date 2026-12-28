"""RAG 知识库：菜谱 + 代换字典 + 厨艺知识 向量化检索

- embedding: fastembed BGE-small-zh-v1.5（本地 ONNX，无需 API key）
- 存储: 预先算好的向量档 data/rag_index/（vectors.npy + meta.json），检索时载入记忆体做余弦相似度
  （原本用 ChromaDB；改成纯档案后不必写入磁碟，可以放在只读的无伺服器环境（Vercel），依赖也少很多）
- 三库合一：recipes / substitutions / knowledge
- 资料（菜谱、知识、代换字典）有改动时 source_digest 会变，启动时自动重建（RAG_AUTO_BUILD=1）
"""
import hashlib
import json
import os
import threading
from pathlib import Path

# 中文 embedding 模型走 hf-mirror（直连 hf.co 超时）
os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

ROOT = Path(__file__).resolve().parents[2]
MODEL_NAME = "BAAI/bge-small-zh-v1.5"

_init_lock = threading.RLock()
_model = None
_index = None          # {"vectors": np.ndarray (N, D) 已正规化, "ids": [...], "docs": [...], "metas": [...], "source_digest": str}


def _index_dir() -> Path:
    return ROOT / "data" / "rag_index"


def _model_dir() -> Path | None:
    """部署时可以给一个「平的」模型资料夹（只含 onnx 与 tokenizer 档），不需下载、不写任何档案"""
    env = os.getenv("RAG_MODEL_DIR")
    if env and Path(env).is_dir():
        return Path(env)
    flat = ROOT / "data" / "models_flat" / "bge-small-zh-v1.5"
    return flat if (flat / "model_optimized.onnx").is_file() else None


def _get_model():
    global _model
    with _init_lock:
        if _model is None:
            from fastembed import TextEmbedding
            flat = _model_dir()
            if flat is not None:
                _model = TextEmbedding(MODEL_NAME, specific_model_path=str(flat))
            else:
                _model = TextEmbedding(MODEL_NAME, cache_dir=str(ROOT / "data" / "models"))
    return _model


def _embed_texts(texts: list[str]):
    """→ (N, D) float32，已 L2 正规化（内积 = 余弦相似度）"""
    import numpy as np
    vecs = np.asarray(list(_get_model().embed(list(texts))), dtype=np.float32)
    norms = np.linalg.norm(vecs, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return vecs / norms


def _load_substitutions() -> dict:
    p = ROOT / "data" / "substitutions.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {}


def _source_digest() -> str:
    digest = hashlib.sha256()
    files = sorted((ROOT / "data" / "recipes").glob("recipe_*.json"))
    files += sorted((ROOT / "data" / "kitchen_knowledge").glob("*.json"))
    files.append(ROOT / "data" / "substitutions.json")
    for path in files:
        if path.is_file():
            digest.update(path.relative_to(ROOT).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def _read_meta() -> dict | None:
    p = _index_dir() / "meta.json"
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def is_index_current() -> bool:
    meta = _read_meta()
    return bool(meta and meta.get("ids") and meta.get("source_digest") == _source_digest()
                and (_index_dir() / "vectors.npy").is_file())


def _load_index():
    global _index
    with _init_lock:
        if _index is None:
            import numpy as np
            meta = _read_meta()
            vec_path = _index_dir() / "vectors.npy"
            if not meta or not vec_path.is_file():
                return None
            _index = {**meta, "vectors": np.load(vec_path)}
    return _index


def _documents() -> tuple[list[str], list[str], list[dict]]:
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
        ids.append(f"s_{name}")
        docs.append(f"代换：没有{name}时，可以用{subs}代替。{info.get('note','')}")
        metas.append({"_type": "substitution", "title": name, "substitutes": subs})
    # 3. 厨艺知识
    for f in sorted((ROOT / "data" / "kitchen_knowledge").glob("*.json")):
        try:
            k = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        ids.append(f"k_{f.stem}")
        docs.append(f"技巧：{k.get('title','')}。{k.get('content','')[:200]}")
        metas.append({"_type": "knowledge", "title": k.get("title", "")})
    return ids, docs, metas


def build_index() -> dict:
    """全量重建索引：菜谱 + 代换字典 + 厨艺知识 → data/rag_index/"""
    global _index
    import numpy as np
    ids, docs, metas = _documents()
    vecs = _embed_texts(docs) if docs else np.zeros((0, 512), dtype=np.float32)
    out = _index_dir()
    out.mkdir(parents=True, exist_ok=True)
    np.save(out / "vectors.npy", vecs.astype(np.float32))
    meta = {"source_digest": _source_digest(), "model": MODEL_NAME, "ids": ids, "docs": docs, "metas": metas}
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    with _init_lock:
        _index = None
    counts = {t: sum(1 for m in metas if m["_type"] == t) for t in ("recipe", "substitution", "knowledge")}
    return {"recipes": counts["recipe"], "substitutions": counts["substitution"],
            "knowledge": counts["knowledge"], "total": len(ids)}


def search(query: str, k: int = 5, type_filter: str | None = None) -> list[dict]:
    """向量检索（可按 _type 过滤：recipe/substitution/knowledge）；score 为余弦距离（越小越像）"""
    if not query or not query.strip():
        return []
    try:
        index = _load_index()
        if index is None or not len(index["ids"]):
            return []
        import numpy as np
        q = _embed_texts([query])[0]
        sims = index["vectors"] @ q
        order = np.argsort(-sims)
        out = []
        for i in order:
            meta = index["metas"][i]
            if type_filter and meta.get("_type") != type_filter:
                continue
            out.append({"content": index["docs"][i], "type": meta.get("_type", ""), "id": meta.get("id", ""),
                        "title": meta.get("title", ""), "score": float(1.0 - sims[i])})
            if len(out) >= k:
                break
        return out
    except Exception:  # noqa: BLE001 — 检索失败就当没有命中，不影响推荐与对话
        return []


def get_substitution(name: str) -> dict | None:
    """精确查代换字典"""
    return _load_substitutions().get(name)


def substitution_hint(name: str) -> str | None:
    """字典没有这个名字时，从索引找同一种食材的条目（柠檬 → 柠檬汁）。

    向量检索一定会给出「最像」的一笔，即使毫不相干（九层塔 → 金针菇），所以名称要对得上才采用。
    """
    for hit in search(f"没有{name} 用什么代替", k=3, type_filter="substitution"):
        title = hit["title"]
        if min(len(title), len(name)) >= 2 and (title in name or name in title):
            return hit["content"]
    return None


def suggest_substitutions(missing_names: list[str]) -> list[dict]:
    """给缺失食材批量找替代方案"""
    subs = _load_substitutions()
    out = []
    for n in missing_names:
        if n in subs:
            out.append({"name": n, **subs[n]})
        else:
            if hint := substitution_hint(n):
                out.append({"name": n, "hint": hint})
    return out


if __name__ == "__main__":
    print("开始建索引...")
    print(f"索引完成: {build_index()}")
    for q in ("没有老抽怎么办", "红烧肉 家常做法"):
        print(f"\n检索测试「{q}」:")
        for h in search(q, k=3):
            print(f"  [{h['type']}] {h['title']}: {h['content'][:60]}")
