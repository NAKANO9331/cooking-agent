// 廚藝知識面板：按食譜食材查刀工/預處理技巧
import { useEffect, useState } from 'react';
import { ChevronDown } from 'lucide-react';
import { api } from '../api';

export default function KnowledgePanel({ recipe }) {
  const [results, setResults] = useState([]);
  const [expanded, setExpanded] = useState(false);

  useEffect(() => {
    // 從食材中挑候選關鍵詞查詢（取前 3 個主食材）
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
            /切|刀|處理|法|技巧|洗淨|去皮|泡發/.test((h.title || '') + (h.content || '').slice(0, 20)));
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
    <div className="w-full max-w-xl material rounded-3xl">
      <button
        onClick={() => setExpanded(!expanded)}
        aria-expanded={expanded}
        className="w-full flex items-center justify-between px-5 py-3 text-sm text-slate-300 hover:text-white"
      >
        <span>不會切、不會處理？查廚藝知識</span>
        <ChevronDown className={`size-4 transition-transform duration-200 ${expanded ? 'rotate-180' : ''}`} aria-hidden="true" />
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
