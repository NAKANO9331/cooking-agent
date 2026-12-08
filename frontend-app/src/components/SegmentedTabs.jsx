// 分段控制：選中的底塊用彈簧滑過去（X 位置與寬度各一個彈簧，連點也能從當前位置轉向）
import { useEffect, useLayoutEffect, useRef } from 'react';
import { createSpring } from '../motion';

export default function SegmentedTabs({ tabs, value, onChange, label }) {
  const wrapRef = useRef(null);
  const indicatorRef = useRef(null);
  const btnRefs = useRef({});
  const springs = useRef(null);

  const measure = () => {
    const btn = btnRefs.current[value];
    return btn ? { x: btn.offsetLeft, w: btn.offsetWidth } : null;
  };

  useLayoutEffect(() => {
    const el = indicatorRef.current;
    const sx = createSpring(0, (x) => { el.style.transform = `translate3d(${x}px,0,0)`; });
    const sw = createSpring(0, (w) => { el.style.width = `${w}px`; });
    springs.current = { sx, sw };
    const m = measure();
    if (m) { sx.set(m.x); sw.set(m.w); }
    const ro = new ResizeObserver(() => {
      const r = measure();
      if (r) { sx.set(r.x); sw.set(r.w); }
    });
    ro.observe(wrapRef.current);
    return () => { ro.disconnect(); sx.stop(); sw.stop(); };
    // 只在掛載時建立；之後由下面的 effect 驅動
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const m = measure();
    if (!m || !springs.current) return;
    springs.current.sx.to(m.x);
    springs.current.sw.to(m.w);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value]);

  const onKeyDown = (e) => {
    const i = tabs.findIndex(t => t.value === value);
    const next = e.key === 'ArrowRight' ? i + 1 : e.key === 'ArrowLeft' ? i - 1 : null;
    if (next === null) return;
    e.preventDefault();
    const t = tabs[(next + tabs.length) % tabs.length];
    onChange(t.value);
    btnRefs.current[t.value]?.focus();
  };

  return (
    <div ref={wrapRef} role="tablist" aria-label={label} onKeyDown={onKeyDown}
      className="relative flex p-1 rounded-full seg-track">
      <span ref={indicatorRef} aria-hidden="true" className="absolute top-1 bottom-1 left-0 rounded-full seg-indicator will-change-transform" />
      {tabs.map(t => {
        const active = t.value === value;
        return (
          <button
            key={t.value}
            ref={el => { btnRefs.current[t.value] = el; }}
            role="tab"
            aria-selected={active}
            tabIndex={active ? 0 : -1}
            onClick={() => onChange(t.value)}
            className={`relative z-10 flex-1 h-9 px-3 rounded-full text-sm whitespace-nowrap active:scale-100 inline-flex items-center justify-center gap-1.5 ${
              active ? 'font-semibold text-slate-100' : 'text-slate-400 hover:text-slate-200'}`}
          >
            {t.icon && <t.icon className="size-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />}{t.label}
          </button>
        );
      })}
    </div>
  );
}
