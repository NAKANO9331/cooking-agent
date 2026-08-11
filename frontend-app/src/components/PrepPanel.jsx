// 备菜流水线面板：选中菜谱 → 洗切/腌制/调汁/开火时间线 + 多菜同烹 Master Timeline
import { useEffect, useState } from 'react';
import { api } from '../api';

export default function PrepPanel({ recipes }) {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [checked, setChecked] = useState({});

  useEffect(() => {
    if (!recipes?.length) { setData(null); return; }
    let cancelled = false;
    setLoading(true);
    (async () => {
      try {
        const r = await api('/api/prep-checklist', { recipes });
        if (!cancelled) {
          setData(r);
          setChecked({});
        }
      } catch (e) { /* 静默 */ }
      finally { if (!cancelled) setLoading(false); }
    })();
    return () => { cancelled = true; };
  }, [recipes]);

  if (!recipes?.length) return null;
  const total = data?.checklist?.total_tasks || 0;
  const done = Object.values(checked).filter(Boolean).length;

  return (
    <div className="mt-5 bg-slate-900/60 border border-slate-800 rounded-2xl overflow-hidden">
      <button
        onClick={() => setData(d => d ? { ...d, _open: !d._open } : d)}
        className="w-full flex items-center justify-between px-5 py-3 text-sm text-slate-300 hover:text-white"
      >
        <span>📋 备菜流水线 {loading ? '（生成中…）' : data ? `（${done}/${total}）` : ''}</span>
        <span>{data?._open ? '收起 ▲' : '展开 ▼'}</span>
      </button>
      {data?._open && (
        <div className="px-5 pb-5 space-y-5">
          {/* 勾选进度 */}
          {total > 0 && (
            <div className="h-1.5 bg-slate-800 rounded-full overflow-hidden">
              <div className="h-full bg-emerald-500 transition-all" style={{ width: `${(done / total) * 100}%` }} />
            </div>
          )}
          {/* 备菜分组 */}
          <div className="space-y-4">
            {data.checklist?.groups?.map(g => (
              <div key={g.name}>
                <div className="text-xs font-bold text-emerald-400 mb-2">{g.name}</div>
                <div className="space-y-1.5">
                  {g.items.map((it, i) => (
                    <label key={i} className="flex items-start gap-2.5 text-sm text-slate-300 cursor-pointer group">
                      <input
                        type="checkbox"
                        checked={!!checked[it]}
                        onChange={() => setChecked(c => ({ ...c, [it]: !c[it] }))}
                        className="mt-0.5 accent-emerald-500"
                      />
                      <span className={checked[it] ? 'line-through text-slate-600' : ''}>{it}</span>
                    </label>
                  ))}
                </div>
              </div>
            ))}
          </div>
          {/* Master Timeline */}
          {data.master_timeline && (
            <div className="bg-slate-950/50 border border-slate-800 rounded-xl p-4">
              <div className="text-xs font-bold text-amber-400 mb-2">⏱️ 多菜同烹 Master Timeline</div>
              <p className="text-xs text-slate-400 mb-3">{data.master_timeline.strategy}</p>
              <div className="space-y-1.5">
                {data.master_timeline.plan?.map(p => (
                  <div key={p.title} className="flex items-center justify-between text-xs">
                    <span className="text-slate-300">{p.title}</span>
                    <span className="text-slate-500">备{p.prep_min}' + 烹{p.cook_min}'</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
