// 備菜流水線面板：選中食譜 → 洗切/醃製/調汁/開火時間線 + 多菜同烹 Master Timeline
import { useEffect, useState } from 'react';
import { ChevronDown } from 'lucide-react';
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
      } catch (e) { /* 靜默 */ }
      finally { if (!cancelled) setLoading(false); }
    })();
    return () => { cancelled = true; };
  }, [recipes]);

  if (!recipes?.length) return null;
  const total = data?.checklist?.total_tasks || 0;
  const done = Object.values(checked).filter(Boolean).length;

  return (
    <div className="mt-5 material rounded-3xl overflow-hidden">
      <button
        onClick={() => setData(d => d ? { ...d, _open: !d._open } : d)}
        className="w-full flex items-center justify-between px-5 py-3 text-sm text-slate-300 hover:text-white"
      >
        <span>備菜流水線 {loading ? '（生成中…）' : data ? `（${done}/${total}）` : ''}</span>
        <ChevronDown className={`size-4 transition-transform duration-200 ${data?._open ? 'rotate-180' : ''}`} aria-hidden="true" />
      </button>
      {data?._open && (
        <div className="px-5 pb-5 space-y-5">
          {/* 勾選進度 */}
          {total > 0 && (
            <div className="h-1.5 bg-slate-800 rounded-full overflow-hidden">
              <div className="h-full bg-emerald-500 transition-colors" style={{ width: `${(done / total) * 100}%` }} />
            </div>
          )}
          {/* 備菜分組 */}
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
              <div className="text-xs font-bold text-amber-400 mb-2">多菜同時烹調的時間安排</div>
              <p className="text-xs text-slate-400 mb-3">{data.master_timeline.strategy}</p>
              <div className="space-y-1.5">
                {data.master_timeline.plan?.map(p => (
                  <div key={p.title} className="flex items-center justify-between text-xs">
                    <span className="text-slate-300">{p.title}</span>
                    <span className="text-slate-500">備{p.prep_min}' + 烹{p.cook_min}'</span>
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
