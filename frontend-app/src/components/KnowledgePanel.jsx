// 厨艺知识面板：按菜谱食材查刀工/预处理技巧
import { useEffect, useState } from 'react';
import { api } from '../api';

export default function KnowledgePanel({ recipe }) {
  const [results, setResults] = useState([]);
  const [expanded, setExpanded] = useState(false);

  useEffect(() => {
    // 从食材中挑候选关键词查询（取前 3 个主食材）
    const names = (recipe.ingredients_used || recipe.ingredients || [])
      .map(i => i.name)
      .filter(Boolean)
      .slice(0, 3);
    let cancelled = false;
    (async () => {
      const found = [];
      for (const name of names) {
        try {
          const r = await api('/api/knowledge/search?q=' + encodeURIComponent(name), null, 'GET');
          const hits = (r.results || []).filter(h =>
            /切|刀|处理|法|技巧|洗净|去皮|泡发/.test((h.title || '') + (h.content || '').slice(0, 20)));
          found.push(...hits);
          if (found.length >= 2) break;
        } catch (e) { /* 忽略 */ }
      }
      if (!cancelled) setResults(found.slice(0, 2));
    })();
    return () => { cancelled = true; };
  }, [recipe]);

  if (!results.length) return null;

  return (
    <div className="w-full max-w-xl bg-slate-900/70 border border-slate-700 rounded-2xl">
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center justify-between px-5 py-3 text-sm text-slate-300 hover:text-white"
      >
        <span>🔪 不会切/不会处理？查厨艺知识</span>
        <span>{expanded ? '收起 ▲' : '展开 ▼'}</span>
      </button>
      {expanded && (
        <div className="px-5 pb-4 space-y-3">
          {results.map((k, i) => (
            <div key={i} className="text-sm">
              <div className="text-emerald-400 font-semibold mb-1">{k.title}</div>
              <div className="text-slate-300 leading-relaxed whitespace-pre-wrap">{k.content}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
