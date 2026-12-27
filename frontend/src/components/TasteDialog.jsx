// 我的口味：標註「我喜歡吃／我不喜歡吃」，推薦時優先喜歡的、避開不喜歡的
// 從頂部「口味」按鈕長出來的彈窗（模態任務 → 變暗遮罩）；改了就存，不用按儲存
import { useEffect, useRef, useState } from 'react';
import { Heart, HeartOff, Plus, X } from 'lucide-react';
import { useOriginFrom, usePresence } from '../hooks';
import { loadTaste, setTaste, useTaste } from '../taste';

// 建議項都對得到推薦規則（類別詞見 app/recommend/recipes.py 的 TASTE_GROUPS）
const SUGGEST = {
  like: ['雞肉', '豬肉', '牛肉', '海鮮', '豆腐', '雞蛋', '番茄', '菇類', '湯'],
  dislike: ['苦瓜', '茄子', '青椒', '香菜', '芹菜', '內臟', '羊肉', '海鮮'],
};

const TONE = {
  like: { chip: 'bg-emerald-500/10 text-emerald-300', icon: 'text-emerald-400' },
  dislike: { chip: 'bg-amber-500/10 text-amber-300', icon: 'text-amber-400' },
};

function TasteSection({ kind, title, Icon, items, taken, onAdd, onRemove }) {
  const [text, setText] = useState('');
  const tone = TONE[kind];
  const submit = (e) => {
    e.preventDefault();
    const terms = text.split(/[、,，\s]+/).map(t => t.trim()).filter(Boolean);
    terms.forEach(t => onAdd(t, kind));
    setText('');
  };
  const suggestions = SUGGEST[kind].filter(s => !taken.has(s));

  return (
    <section aria-labelledby={`taste-${kind}`} className="rounded-2xl bg-slate-950/50 p-4">
      <h4 id={`taste-${kind}`} className="flex items-center gap-1.5 text-sm font-semibold text-slate-100 mb-2.5">
        <Icon className={`size-4 ${tone.icon}`} strokeWidth={1.75} aria-hidden="true" />{title}
        <span className="text-xs font-normal text-slate-500 font-mono">{items.length}</span>
      </h4>
      <div className="flex flex-wrap gap-1.5 min-h-8">
        {items.map(t => (
          <span key={t} className={`h-8 inline-flex items-center gap-1 pl-3 pr-1 rounded-full text-xs font-medium ${tone.chip}`}>
            {t}
            <button onClick={() => onRemove(t)} aria-label={`取消${title}：${t}`}
              className="w-6 h-6 rounded-full grid place-items-center opacity-70 hover:opacity-100 hover:bg-slate-700/60"><X className="size-3.5" /></button>
          </span>
        ))}
        {!items.length && <span className="text-xs text-slate-500 self-center">還沒有標註</span>}
      </div>
      <form onSubmit={submit} className="mt-3 flex gap-2">
        <input
          value={text}
          onChange={e => setText(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && e.nativeEvent.isComposing) e.preventDefault(); }}
          placeholder={kind === 'like' ? '例：番茄、麻婆豆腐' : '例：苦瓜、內臟'}
          aria-label={`新增${title}`}
          maxLength={40}
          className="flex-1 min-w-0 h-9 bg-slate-900/70 rounded-xl px-3 text-sm text-slate-100 placeholder-slate-500 border border-slate-700/60 focus:outline-none focus:border-emerald-500/60"
        />
        <button type="submit" disabled={!text.trim()}
          className="h-9 px-3.5 rounded-xl bg-slate-800 hover:bg-slate-700 disabled:opacity-40 text-xs font-semibold text-slate-200">加入</button>
      </form>
      {suggestions.length > 0 && (
        <div className="mt-2.5 flex flex-wrap gap-1.5" aria-label="常見選項">
          {suggestions.map(s => (
            <button key={s} onClick={() => onAdd(s, kind)}
              className="h-7 pl-2 pr-2.5 rounded-full text-[11px] text-slate-400 bg-slate-800/50 hover:bg-slate-700/70 hover:text-slate-200 inline-flex items-center gap-0.5">
              <Plus className="size-3" strokeWidth={2} />{s}
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

export default function TasteDialog({ open, anchor, onClose, toast }) {
  const [mounted, state] = usePresence(open);
  const panelRef = useRef(null);
  const { likes, dislikes } = useTaste();
  useOriginFrom(panelRef, anchor, mounted);
  useEffect(() => {
    if (!open) return undefined;
    loadTaste();
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);
  if (!mounted) return null;

  const change = async (term, kind) => {
    if (!(await setTaste(term, kind))) toast?.('儲存失敗，請稍後再試');
  };
  const taken = new Set([...likes, ...dislikes]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 scrim scrim-fade" data-state={state} onClick={onClose} />
      <div ref={panelRef} role="dialog" aria-modal="true" aria-labelledby="taste-title" data-state={state}
        className="materialize relative w-full max-w-md max-h-[calc(100dvh-2rem)] overflow-y-auto material-thick bg-slate-900 rounded-3xl p-5">
        <div className="flex items-start justify-between gap-3 mb-4">
          <div>
            <h3 id="taste-title" className="text-lg font-semibold text-slate-100">我的口味</h3>
            <p className="text-xs text-slate-400 mt-0.5">可以是食材、類別或菜名。推薦時會優先排進喜歡的，避開不喜歡的；過敏或完全不能吃的，直接在對話助手裡說一聲</p>
          </div>
          <button onClick={onClose} aria-label="關閉" className="shrink-0 w-9 h-9 -mr-1 rounded-full grid place-items-center bg-slate-800/70 hover:bg-slate-700 text-slate-300"><X className="size-4" /></button>
        </div>
        <div className="space-y-3">
          <TasteSection kind="like" title="我喜歡吃" Icon={Heart} items={likes} taken={taken}
            onAdd={change} onRemove={(t) => change(t, null)} />
          <TasteSection kind="dislike" title="我不喜歡吃" Icon={HeartOff} items={dislikes} taken={taken}
            onAdd={change} onRemove={(t) => change(t, null)} />
        </div>
      </div>
    </div>
  );
}
