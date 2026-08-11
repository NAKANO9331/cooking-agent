// 🚨 翻车救场小工具：咸了/酸了/太辣 → 紧急补救公式
import { useState } from 'react';
import { api } from '../api';

export default function RescueTool() {
  const [open, setOpen] = useState(false);
  const [problem, setProblem] = useState('');
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(false);

  const quick = ['咸了', '太辣', '酸了', '糊了', '汤太稀', '肉太老'];

  const search = async (p) => {
    const q = p || problem;
    if (!q.trim()) return;
    setLoading(true);
    try {
      const r = await api('/api/rescue?problem=' + encodeURIComponent(q), null, 'GET');
      setResults(r.results || []);
    } catch (e) {
      setResults([{ problem: '出错', fixes: [e.message] }]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="mt-4 bg-slate-900/60 border border-slate-800 rounded-2xl overflow-hidden">
      <button
        onClick={() => setOpen(o => !o)}
        className="w-full flex items-center justify-between px-5 py-3 text-sm text-slate-300 hover:text-white"
      >
        <span>🚨 翻车救场</span>
        <span>{open ? '收起 ▲' : '展开 ▼'}</span>
      </button>
      {open && (
        <div className="px-5 pb-5">
          <div className="flex gap-2">
            <input
              value={problem}
              onChange={e => setProblem(e.target.value)}
              onKeyDown={e => { if (e.key === 'Enter') search(); }}
              placeholder="例：菜做咸了 / 太辣了 / 汤太稀"
              className="flex-1 bg-slate-950/60 border border-slate-800 rounded-xl px-3 py-2.5 text-sm text-slate-200 placeholder-slate-600 focus:outline-none focus:border-emerald-500/50"
            />
            <button
              onClick={() => search()}
              disabled={loading}
              className="px-4 py-2.5 bg-emerald-500 hover:bg-emerald-400 disabled:opacity-50 text-slate-950 font-bold rounded-xl text-sm"
            >救场</button>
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
                  <div className="text-sm font-bold text-amber-300 mb-1.5">🔥 {r.problem}</div>
                  <div className="space-y-1">
                    {r.fixes.map((f, j) => (
                      <div key={j} className="text-sm text-slate-300 flex items-start gap-2">
                        <span className="text-emerald-400 mt-0.5">✔</span>{f}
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
