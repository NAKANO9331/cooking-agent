// 「問問大廚」：從底部往上滑出來的對話面板；拉住上面的把手往下拖就收起來（或點外面、按 Esc）
import { useEffect, useRef, useState } from 'react';
import { usePresence } from '../hooks';

export default function ChatSheet({ open, onClose, children }) {
  const [mounted, state] = usePresence(open, 320);
  const [drag, setDrag] = useState(0);
  const start = useRef(null);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);
  if (!mounted) return null;

  const onDown = (e) => { start.current = e.clientY; e.currentTarget.setPointerCapture?.(e.pointerId); };
  const onMove = (e) => { if (start.current !== null) setDrag(Math.max(0, e.clientY - start.current)); };
  const onUp = () => {
    if (start.current === null) return;
    start.current = null;
    if (drag > 90) onClose();
    setDrag(0);
  };

  return (
    <div className="fixed inset-0 z-40">
      <div className="absolute inset-0 scrim scrim-fade" data-state={state} onClick={onClose} />
      <div role="dialog" aria-modal="true" aria-label="問問大廚" data-state={state}
        style={drag ? { transform: `translateY(${drag}px)`, transition: 'none' } : undefined}
        className="sheet absolute inset-x-0 bottom-0 top-[max(2.5rem,env(safe-area-inset-top))] mx-auto max-w-2xl bg-slate-900 rounded-t-[28px] border-t-[1.5px] border-x-[1.5px] border-[var(--line)]/15 shadow-2xl flex flex-col pb-[env(safe-area-inset-bottom)]">
        <div onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerCancel={onUp}
          className="shrink-0 h-6 grid place-items-center cursor-grab touch-none" aria-hidden="true">
          <span className="w-10 h-1.5 rounded-full bg-slate-600/60" />
        </div>
        <div className="flex-1 min-h-0">{children}</div>
      </div>
    </div>
  );
}
