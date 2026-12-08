// 翻車救場小工具：鹹了/酸了/太辣 → 緊急補救公式
import { useState } from 'react';
import { Check, ChevronDown } from 'lucide-react';
import { api } from '../api';

export default function RescueTool() {
  const [open, setOpen] = useState(false);
  const [problem, setProblem] = useState('');
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);

  const quick = ['鹹了', '太辣', '酸了', '糊了', '湯太稀', '肉太老'];

  const search = async (p) => {
    const q = p || problem;
    if (!q.trim()) return;
    setLoading(true);
    try {
      const r = await api('/api/rescue?problem=' + encodeURIComponent(q), null, 'GET');
      setResults(r.results || []);
    } catch (e) {
      setResults([{ problem: '出錯', fixes: [e.message] }]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mt-4 material rounded-3xl overflow-hidden">
      <button
        onClick={() => setOpen(o => !o)}
        className="w-full flex items-center justify-between px-5 py-3 text-sm text-slate-300 hover:text-white"
      >
        <span>翻車救場</span>
        <ChevronDown className={`size-4 transition-transform duration-200 ${open ? 'rotate-180' : ''}`} aria-hidden="true" />
      </button>
      {open && (
        <div className="px-5 pb-5">
          <div className="flex gap-2">
            <input
              value={problem}
              onChange={e => setProblem(e.target.value)}
              onKeyDown={e => { if (e.key === 'Enter') search(); }}
              placeholder="例：菜做鹹了 / 太辣了 / 湯太稀"
              className="flex-1 bg-slate-950/60 border border-slate-800 rounded-xl px-3 py-2.5 text-sm text-slate-200 placeholder-slate-600 focus:outline-none focus:border-emerald-500/50"
            />
            <button
              onClick={() => search()}
              disabled={loading}
              className="px-4 py-2.5 bg-emerald-500 hover:brightness-110 disabled:opacity-50 text-on-accent font-bold rounded-xl text-sm"
            >救場</button>
          </div>
          <div className="flex flex-wrap gap-1.5 mt-2.5">
            {quick.map(q => (
              <button key={q} onClick={() => { setProblem(q); search(q); }}
                className="text-xs px-2.5 py-1 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-lg transition">
                {q}
              </button>
            ))}
          </div>
          {results.length > 0 && (
            <div className="mt-3 space-y-2">
              {results.map((r, i) => (
                <div key={i} className="bg-amber-500/10 border border-amber-500/30 rounded-xl p-3">
                  <div className="text-sm font-bold text-amber-300 mb-1.5">{r.problem}</div>
                  <div className="space-y-1">
                    {r.fixes.map((f, j) => (
                      <div key={j} className="text-sm text-slate-300 flex items-start gap-2">
                        <Check className="size-4 mt-0.5 shrink-0 text-emerald-400" strokeWidth={2} aria-hidden="true" />{f}
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
