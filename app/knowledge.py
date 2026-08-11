"""厨艺知识库：刀工/预处理/技巧查询（data/kitchen_knowledge/*.json）"""
import json
from pathlib import Path

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "data" / "kitchen_knowledge"
_cache: list[dict] | None = None


def load_knowledge() -> list[dict]:
    """加载全部厨艺知识"""
    global _cache
    if _cache is None:
        _cache = []
        for f in sorted(KNOWLEDGE_DIR.glob("*.json")):
            try:
                _cache.append(json.loads(f.read_text(encoding="utf-8")))
            except (json.JSONDecodeError, OSError):
                continue
    return _cache


def search(query: str, limit: int = 5) -> list[dict]:
    """关键词搜索：标题/内容匹配（简单子串，后续可升级为向量检索）"""
    if not query:
        return []
    items = load_knowledge()
    hits = []
    for it in items:
        text = it.get("title", "") + it.get("content", "")
        if query in it.get("title", "") or query in it.get("content", ""):
            hits.append(it)
    return hits[:limit]


def get_knowledge_by_ingredient(ingredient: str) -> list[dict]:
    """按食材查预处理知识（如"苦瓜"→苦瓜预处理）"""
    return search(ingredient, limit=3)
