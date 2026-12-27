// 食譜卡片元件（按前端打磨方案重構：深色 + 消庫存標記 + 缺料黃/已有綠）
import { useEffect, useState } from 'react';
import { Check, ChevronRight, CircleCheck, Clock, Flame, Heart, HeartOff, Plus, Salad, ShoppingCart, TriangleAlert } from 'lucide-react';
import { api } from '../api';
import { setTaste, useTaste } from '../taste';

// 卡片上直接標註「喜歡／不喜歡這道」：存成口味（菜名），之後推薦會優先／避開
function TasteButtons({ title }) {
  const { likes, dislikes } = useTaste();
  const kind = likes.includes(title) ? 'like' : dislikes.includes(title) ? 'dislike' : null;
  const btn = 'h-8 px-3 rounded-full text-xs font-medium inline-flex items-center gap-1.5';
  return (
    <div className="mt-3 flex items-center gap-1.5" role="group" aria-label="標註口味">
      <button onClick={() => setTaste(title, kind === 'like' ? null : 'like')} aria-pressed={kind === 'like'}
        className={`${btn} ${kind === 'like' ? 'bg-emerald-500/15 text-emerald-300' : 'text-slate-400 hover:bg-slate-800 hover:text-slate-200'}`}>
        <Heart className="size-3.5" strokeWidth={1.75} fill={kind === 'like' ? 'currentColor' : 'none'} />
        {kind === 'like' ? '已標為喜歡' : '喜歡'}
      </button>
      <button onClick={() => setTaste(title, kind === 'dislike' ? null : 'dislike')} aria-pressed={kind === 'dislike'}
        className={`${btn} ${kind === 'dislike' ? 'bg-amber-500/15 text-amber-300' : 'text-slate-400 hover:bg-slate-800 hover:text-slate-200'}`}>
        <HeartOff className="size-3.5" strokeWidth={1.75} />
        {kind === 'dislike' ? '之後不再推薦' : '不喜歡'}
      </button>
    </div>
  );
}

export default function RecipeCard({ recipe, isSelected, onToggleSelect, onCookStart, selectLabel }) {
  const totalTime = recipe.prep_time_minutes + recipe.cook_time_minutes;
  const perServingCalories = Math.round(recipe.calories_kcal / (recipe.servings || 2));
  const missing = (recipe.ingredients_used || []).filter(i => !i.is_existing);
  const isBulk = recipe._bulk === true;
  const diet = recipe._diet;
  const dietColor = diet?.score >= 80 ? 'text-emerald-400' : diet?.score >= 60 ? 'text-lime-400' : diet?.score >= 40 ? 'text-amber-400' : 'text-red-400';
  // 缺料替代方案（最多查 2 個主缺料）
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
        } catch (e) { /* 無替代方案 */ }
      }
      if (!cancelled) setSubs(out);
    })();
    return () => { cancelled = true; };
  }, [recipe.id]);

  return (
    <div className={`relative flex flex-col justify-between rounded-3xl bg-slate-900 overflow-hidden shadow-sm transition-shadow duration-200
      ${isSelected ? 'ring-2 ring-emerald-500' : 'ring-1 ring-slate-700/50'}`}>
      {/* 卡片頭部 */}
      <div className="p-5 border-b border-slate-800/80">
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1 mb-1 whitespace-nowrap">
              <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-slate-800 text-slate-300">
                {recipe.difficulty || "簡單"}
              </span>
              <span className="text-xs font-medium text-slate-400 inline-flex items-center gap-1"><Clock className="size-3.5" strokeWidth={1.75} />{totalTime} 分鐘</span>
              {isBulk ? (
                <span className="text-xs font-medium text-amber-400 inline-flex items-center gap-1"><Flame className="size-3.5" strokeWidth={1.75} />批次配方</span>
              ) : (
                <span className="text-xs font-medium text-slate-400 inline-flex items-center gap-1"><Flame className="size-3.5" strokeWidth={1.75} />{perServingCalories} kcal/份</span>
              )}
              {diet && !isBulk && (
                <span className={`text-xs font-medium inline-flex items-center gap-1 ${dietColor}`}><Salad className="size-3.5" strokeWidth={1.75} />膳食 {diet.score} 分</span>
              )}
              {recipe._liked?.length > 0 && (
                <span className="text-xs font-medium inline-flex items-center gap-1 text-emerald-400" title={`你喜歡：${recipe._liked.join('、')}`}>
                  <Heart className="size-3.5" strokeWidth={1.75} fill="currentColor" fillOpacity={0.25} />合你口味
                </span>
              )}
            </div>
            <h3 className="text-xl font-bold text-slate-100">{recipe.title}</h3>
          </div>
          <button
            onClick={() => onToggleSelect(recipe.id)}
            aria-pressed={isSelected}
            className={`flex items-center gap-1.5 h-9 px-3.5 rounded-full text-xs font-semibold whitespace-nowrap ${
              isSelected
                ? 'bg-emerald-500 text-on-accent'
                : 'bg-slate-800 hover:bg-slate-700 text-slate-200'
            }`}
          >
            {isSelected
              ? <><Check className="size-3.5" strokeWidth={2.25} />已選擇</>
              : selectLabel ? <><ShoppingCart className="size-3.5" strokeWidth={2} />{selectLabel}</> : <><Plus className="size-3.5" strokeWidth={2.25} />選它</>}
          </button>
        </div>
        <p className="text-xs text-slate-400 mt-2 line-clamp-2">{recipe.description}</p>
        <TasteButtons title={recipe.title} />
      </div>

      {/* 食材比對與分析區 */}
      <div className="p-5 space-y-4 flex-1">
        <div>
          <div className="text-xs font-semibold text-slate-400 mb-2 flex justify-between">
            <span>所需食材</span>
            {missing.length > 0
              ? <span className="text-amber-400 inline-flex items-center gap-1"><ShoppingCart className="size-3.5" strokeWidth={1.75} />補 {missing.length} 樣就能做</span>
              : <span className="text-emerald-400 inline-flex items-center gap-1"><CircleCheck className="size-3.5" strokeWidth={1.75} />可直接做</span>}
          </div>
          <div className="flex flex-wrap gap-1.5">
            {recipe.ingredients_used.map((item, idx) => (
              <span
                key={idx}
                className={`text-xs px-2.5 py-1 rounded-full font-medium flex items-center gap-1 ${
                  item.is_existing
                    ? 'bg-emerald-500/10 text-emerald-300'
                    : 'bg-slate-800/70 text-slate-400'
                }`}
              >
                {item.is_existing
                  ? <Check className="size-3" strokeWidth={2.5} aria-label="冰箱有" />
                  : <Plus className="size-3" strokeWidth={2.5} aria-label="要買" />}
                {item.name} {item.amount}{item.unit}
              </span>
            ))}
            {Object.entries(subs).map(([name, alts]) => (
              alts && (
                <span key={'sub-' + name} className="text-[11px] px-2.5 py-1 rounded-full bg-teal-500/10 text-teal-300">
                  {name}可換{alts.join('/')}
                </span>
              )
            ))}
          </div>
        </div>

        {/* 調料精準量化 */}
        <div>
          <div className="text-xs font-semibold text-slate-400 mb-1.5">調料說明</div>
          <div className="text-xs text-slate-300 bg-slate-950/40 px-3 py-2.5 rounded-2xl flex flex-wrap gap-x-3 gap-y-1">
            {recipe.seasonings.map((s, idx) => (
              <span key={idx}>
                {s.name} <strong className="text-slate-200">{s.amount}{s.unit}</strong>
                {!s.is_existing && <TriangleAlert className="inline size-3.5 ml-0.5 -mt-0.5 text-amber-400" strokeWidth={2} aria-label="家裡可能沒有" />}
              </span>
            ))}
          </div>
        </div>
      </div>

      {/* 底部操作區 */}
      <div className="px-5 py-3 bg-slate-950/40 border-t border-slate-800/80 flex items-center justify-between gap-3">
        <div className="text-xs text-slate-400">
          蛋白質 <strong className="text-emerald-400">{recipe.nutrition_highlights?.protein_g || 0}g</strong>
          <span className="mx-1 text-slate-600">·</span>
          碳水 <strong className="text-slate-300">{recipe.nutrition_highlights?.carbs_g || 0}g</strong>
          <span className="mx-1 text-slate-600">·</span>
          脂肪 <strong className="text-slate-300">{recipe.nutrition_highlights?.fat_g || 0}g</strong>
        </div>
        <button
          onClick={() => onCookStart(recipe)}
          className="h-9 pl-4 pr-3 bg-emerald-500 hover:brightness-110 text-on-accent text-xs font-semibold rounded-full whitespace-nowrap inline-flex items-center gap-0.5"
        >
          開始做這道菜<ChevronRight className="size-4" strokeWidth={2.25} />
        </button>
      </div>
    </div>
  );
}
