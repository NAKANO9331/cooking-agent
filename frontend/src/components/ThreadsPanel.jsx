// 對話紀錄：從「紀錄」按鈕長出來的彈出視窗，列出過去的對話（最近的在前），可以切換、改名、刪除
// 跟隱私設定一樣不加變暗遮罩，點外面或按 Esc 關閉
import { useEffect, useRef, useState } from 'react';
import { Check, MessageSquare, Pencil, Plus, Trash2, X } from 'lucide-react';
import { useOriginFrom, usePresence } from '../hooks';

function when(sec) {
  const d = new Date(sec * 1000);
  const now = new Date();
  const diff = (now - d) / 1000;
  if (diff < 60) return '剛剛';
  if (diff < 3600) return `${Math.floor(diff / 60)} 分鐘前`;
  const hm = `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  if (d.toDateString() === now.toDateString()) return `今天 ${hm}`;
  const y = new Date(now);
  y.setDate(now.getDate() - 1);
  if (d.toDateString() === y.toDateString()) return `昨天 ${hm}`;
  return `${d.getMonth() + 1}/${d.getDate()}`;
}

function ThreadRow({ thread, current, onSelect, onRename, onDelete }) {
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(thread.title);
  const inputRef = useRef(null);
  useEffect(() => { if (editing) inputRef.current?.select(); }, [editing]);

  const save = async () => {
    const t = title.trim();
    if (t && t !== thread.title && !(await onRename(thread.thread_id, t))) return;
    if (!t) setTitle(thread.title);
    setEditing(false);
  };

  if (editing) {
    return (
      <div className="flex items-center gap-1 px-2 py-1.5">
        <input ref={inputRef} value={title} onChange={e => setTitle(e.target.value)} maxLength={40}
          aria-label="對話名稱"
          onKeyDown={e => {
            if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); save(); }
            if (e.key === 'Escape') { e.stopPropagation(); setTitle(thread.title); setEditing(false); }
          }}
          className="flex-1 min-w-0 h-9 bg-slate-950/70 rounded-xl px-3 text-sm text-slate-100 border border-slate-700/60 focus:outline-none focus:border-emerald-500/60" />
        <button onClick={save} aria-label="儲存名稱" className="h-9 w-9 rounded-full grid place-items-center text-emerald-400 hover:bg-emerald-500/10"><Check className="size-4" /></button>
        <button onClick={() => { setTitle(thread.title); setEditing(false); }} aria-label="取消改名" className="h-9 w-9 rounded-full grid place-items-center text-slate-400 hover:bg-slate-800"><X className="size-4" /></button>
      </div>
    );
  }
  return (
    <div className={`group flex items-center gap-1 rounded-2xl pr-1 ${current ? 'bg-emerald-500/10' : 'hover:bg-slate-800/60'}`}>
      <button onClick={() => onSelect(thread.thread_id)} aria-current={current ? 'true' : undefined}
        className="flex-1 min-w-0 text-left pl-3 py-2.5 flex items-center gap-2.5">
        <MessageSquare className={`size-4 shrink-0 ${current ? 'text-emerald-400' : 'text-slate-500'}`} strokeWidth={1.75} />
        <span className="min-w-0">
          <span className={`block truncate text-sm ${current ? 'text-emerald-200' : 'text-slate-200'}`}>{thread.title}</span>
          <span className="block text-[11px] text-slate-500">{when(thread.updated_at)}</span>
        </span>
      </button>
      <span className="flex sm:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100 transition-opacity">
        <button onClick={() => setEditing(true)} aria-label={`改名：${thread.title}`} title="改名"
          className="h-8 w-8 rounded-full grid place-items-center text-slate-500 hover:text-slate-200 hover:bg-slate-700/60"><Pencil className="size-3.5" strokeWidth={1.75} /></button>
        <button onClick={() => onDelete(thread)} aria-label={`刪除：${thread.title}`} title="刪除"
          className="h-8 w-8 rounded-full grid place-items-center text-slate-500 hover:text-red-400 hover:bg-red-500/10"><Trash2 className="size-3.5" strokeWidth={1.75} /></button>
      </span>
    </div>
  );
}

export default function ThreadsPanel({ open, threads, loading, currentId, onSelect, onNew, onRename, onDelete, onClose, anchorRef }) {
  const [mounted, state] = usePresence(open, 260);
  const panelRef = useRef(null);
  const [anchor, setAnchor] = useState(null);
  useEffect(() => { if (open) setAnchor(anchorRef.current?.getBoundingClientRect() || null); }, [open, anchorRef]);
  useOriginFrom(panelRef, anchor, mounted);
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    const onDown = (e) => {
      if (!panelRef.current?.contains(e.target) && !anchorRef.current?.contains(e.target)) onClose();
    };
    window.addEventListener('keydown', onKey);
    window.addEventListener('pointerdown', onDown);
    return () => { window.removeEventListener('keydown', onKey); window.removeEventListener('pointerdown', onDown); };
  }, [open, onClose, anchorRef]);
  if (!mounted) return null;

  return (
    <div ref={panelRef} role="dialog" aria-label="對話紀錄" data-state={state}
      className="materialize absolute z-20 right-3 top-14 w-[min(22rem,calc(100%-1.5rem))] material-thick bg-slate-900 rounded-3xl p-2 text-sm flex flex-col max-h-[min(28rem,calc(100%-4.5rem))]">
      <div className="flex items-center justify-between pl-3 pr-1 pt-1 pb-2">
        <span className="font-semibold text-slate-100">對話紀錄</span>
        <button onClick={onNew} className="h-8 px-3 rounded-full text-xs font-semibold text-emerald-400 hover:bg-emerald-500/10 inline-flex items-center gap-1"><Plus className="size-3.5" />新對話</button>
      </div>
      <div className="overflow-y-auto min-h-0 space-y-0.5">
        {threads.map(t => (
          <ThreadRow key={t.thread_id} thread={t} current={t.thread_id === currentId}
            onSelect={onSelect} onRename={onRename} onDelete={onDelete} />
        ))}
        {!threads.length && (
          <p className="px-3 py-6 text-center text-xs text-slate-500">{loading ? '載入中…' : '還沒有對話紀錄，聊幾句就會出現在這裡'}</p>
        )}
      </div>
    </div>
  );
}
