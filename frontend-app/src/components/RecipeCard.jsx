// 菜谱卡片组件（按前端打磨方案重构：深色 + 消库存标记 + 缺料黄/已有绿）
import { useEffect, useState } from 'react';
import { api } from '../api';

export default function RecipeCard({ recipe, isSelected, onToggleSelect, onCookStart }) {
  const totalTime = recipe.prep_time_minutes + recipe.cook_time_minutes;
  const perServingCalories = Math.round(recipe.calories_kcal / (recipe.servings || 2));
  const missing = (recipe.ingredients_used || []).filter(i => !i.is_existing);
  const isBulk = recipe._bulk === true;
  const cost = recipe._cost?.per_serving;
  const diet = recipe._diet;
  const dietColor = diet?.score >= 80 ? 'text-emerald-400' : diet?.score >= 60 ? 'text-lime-400' : diet?.score >= 40 ? 'text-amber-400' : 'text-red-400';
  // 缺料替代方案（最多查 2 个主缺料）
  const [subs, setSubs] = useState({});
  useEffect(() => {
    if (!missing.length) return;
    let cancelled = false;
    (async () => {
      const out = {};
      for (const m of missing.slice(0, 2)) {
        try {
          const r = await api('/api/substitutions?name=' + encodeURIComponent(m.name), null, 'GET');
          if (!cancelled) out[m.name] = r.substitutes?.slice(0, 2) || null;
        } catch (e) { /* 无替代方案 */ }
      }
      if (!cancelled) setSubs(out);
    })();
    return () => { cancelled = true; };
  }, [recipe.id]);

  return (
    <div className={`relative flex flex-col justify-between rounded-2xl border transition-all duration-200 overflow-hidden shadow-sm hover:shadow-md
      ${isSelected
        ? 'border-emerald-500 bg-emerald-950/20 ring-2 ring-emerald-500/30'
        : 'border-slate-800 bg-slate-900/60 hover:border-slate-700'}`}>
      {/* 卡片头部 */}
      <div className="p-5 border-b border-slate-800/80">
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-slate-800 text-slate-300 border border-slate-700">
                {recipe.difficulty || "简单"}
              </span>
              <span className="text-xs font-medium text-slate-400">⏱️ {totalTime} 分钟</span>
              {isBulk ? (
                <span className="text-xs font-medium text-amber-400/90">🔥 批量配方</span>
              ) : (
                <span className="text-xs font-medium text-slate-400">🔥 {perServingCalories} kcal/份</span>
              )}
              {cost != null && !isBulk && (
                <span className="text-xs font-medium text-emerald-400/90">💰 {cost} 元/份</span>
              )}
              {diet && !isBulk && (
                <span className={`text-xs font-medium ${dietColor}`}>🥗 膳食{diet.score}分</span>
              )}
            </div>
            <h3 className="text-xl font-bold text-slate-100 tracking-tight">{recipe.title}</h3>
          </div>
          <button
            onClick={() => onToggleSelect(recipe.id)}
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold transition-all whitespace-nowrap ${
              isSelected
                ? 'bg-emerald-500 text-slate-950 shadow-lg shadow-emerald-500/20'
                : 'bg-slate-800 hover:bg-slate-700 text-slate-300'
            }`}
          >
            {isSelected ? '✓ 已选择' : '+ 选它'}
          </button>
        </div>
        <p className="text-xs text-slate-400 mt-2 line-clamp-2">{recipe.description}</p>
      </div>

      {/* 食材比对与分析区 */}
      <div className="p-5 space-y-4 flex-1">
        <div>
          <div className="text-xs font-semibold text-slate-400 mb-2 flex justify-between">
            <span>所需食材</span>
            {missing.length > 0
              ? <span className="text-amber-400">🛒 补 {missing.length} 样就能做</span>
              : <span className="text-emerald-400">✅ 可直接做</span>}
          </div>
          <div className="flex flex-wrap gap-1.5">
            {recipe.ingredients_used.map((item, idx) => (
              <span
                key={idx}
                className={`text-xs px-2.5 py-1 rounded-lg font-medium border flex items-center gap-1 ${
                  item.is_existing
                    ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/20'
                    : 'bg-slate-800/60 text-slate-400 border-slate-700/60'
                }`}
              >
                {item.is_existing ? '🧊' : '➕'} {item.name} {item.amount}{item.unit}
              </span>
            ))}
            {Object.entries(subs).map(([name, alts]) => (
              alts && (
                <span key={'sub-' + name} className="text-[10px] px-2 py-0.5 rounded-lg bg-teal-500/10 text-teal-300 border border-teal-500/20">
                  {name}可换{alts.join('/')}
                </span>
              )
            ))}
          </div>
        </div>

        {/* 调料精准量化 */}
        <div>
          <div className="text-xs font-semibold text-slate-400 mb-1.5">调料说明</div>
          <div className="text-xs text-slate-300 bg-slate-950/40 p-2.5 rounded-xl border border-slate-800/50 flex flex-wrap gap-x-3 gap-y-1">
            {recipe.seasonings.map((s, idx) => (
              <span key={idx}>
                {s.name} <strong className="text-slate-200">{s.amount}{s.unit}</strong>
                {!s.is_existing && <span className="text-amber-400">⚠️</span>}
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* 底部操作区 */}
      <div className="px-5 py-3.5 bg-slate-950/60 border-t border-slate-800/80 flex items-center justify-between">
        <div className="text-xs text-slate-400">
          蛋白质 <strong className="text-emerald-400">{recipe.nutrition_highlights?.protein_g || 0}g</strong>
          <span className="mx-1 text-slate-600">·</span>
          碳水 <strong className="text-slate-300">{recipe.nutrition_highlights?.carbs_g || 0}g</strong>
          <span className="mx-1 text-slate-600">·</span>
          脂肪 <strong className="text-slate-300">{recipe.nutrition_highlights?.fat_g || 0}g</strong>
        </div>
        <button
          onClick={() => onCookStart(recipe)}
          className="px-4 py-2 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-bold rounded-xl transition"
        >
          开始做这道菜 →
        </button>
      </div>
    </div>
  );
}
