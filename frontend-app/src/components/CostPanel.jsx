// 伙食账本面板：选中菜 → 菜单成本 + 人均 + 控成本建议
import { useEffect, useState } from 'react';
import { api } from '../api';

export default function CostPanel({ recipes }) {
  const [data, setData] = useState(null);
  const [weekly, setWeekly] = useState(null);

  useEffect(() => {
    if (!recipes?.length) { setData(null); return; }
    let cancelled = false;
    (async () => {
      try {
        const r = await api('/api/cost/menu', { recipes });
        if (!cancelled) setData(r);
      } catch (e) { /* 静默 */ }
    })();
    (async () => {
      try {
        const w = await api('/api/budget/weekly', null, 'GET');
        if (!cancelled) setWeekly(w);
      } catch (e) { /* 静默 */ }
    })();
    return () => { cancelled = true; };
  }, [recipes]);

  if (!recipes?.length) return null;

  return (
    <div className="mt-4 bg-slate-900/60 border border-slate-800 rounded-2xl p-5">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-bold text-slate-300">💰 伙食账本</h3>
        <span className="text-xs text-slate-500">菜市参考均价，可自定义</span>
      </div>
      {data && (
        <>
          <div className="grid grid-cols-3 gap-3 mb-3">
            <div className="bg-slate-950/50 rounded-xl p-3 text-center">
              <div className="text-lg font-black text-emerald-400">{data.total_cost} 元</div>
              <div className="text-[10px] text-slate-500">本餐合计</div>
            </div>
            <div className="bg-slate-950/50 rounded-xl p-3 text-center">
              <div className="text-lg font-black text-emerald-400">{data.per_person} 元</div>
              <div className="text-[10px] text-slate-500">人均（{data.persons}人）</div>
            </div>
            <div className="bg-slate-950/50 rounded-xl p-3 text-center">
              <div className="text-lg font-black text-amber-400">{data.dish_count} 道</div>
              <div className="text-[10px] text-slate-500">菜品数</div>
            </div>
          </div>
          <p className="text-xs text-emerald-400/90 mb-3">{data.suggestion}</p>
          <div className="space-y-1.5">
            {data.dishes.map(d => (
              <div key={d.title} className="flex items-center justify-between text-xs">
                <span className="text-slate-300">{d.title}</span>
                <span className="text-slate-500">{d.total_cost} 元（{d.per_serving} 元/份）</span>
              </div>
            ))}
          </div>
        </>
      )}
      {weekly && weekly.total_lists > 0 && (
        <div className="mt-4 pt-3 border-t border-slate-800">
          <div className="text-xs text-slate-400">📊 近 7 天采购：{weekly.total_lists} 次清单 / {weekly.total_items} 条目</div>
          <div className="flex gap-1.5 mt-2">
            {weekly.days.map(d => (
              <div key={d.date} className="flex-1 text-center bg-slate-950/50 rounded-lg py-1.5">
                <div className="text-[10px] text-slate-500">{d.date}</div>
                <div className="text-xs font-bold text-slate-300">{d.items}</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
