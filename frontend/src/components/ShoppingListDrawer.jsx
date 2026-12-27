// 購物清單抽屜：右側滑入、往右滑出（同一條路徑），可以直接用手指／滑鼠往右甩掉
// - 拖曳 1:1 跟手；往左拉過頭有橡皮筋阻力
// - 放開時依速度投射決定關閉或彈回，並把手指速度交給彈簧
// - 關閉動畫途中可以再抓住拉回來（彈簧從畫面上的當前位置繼續）
// - 減少動態效果：拖曳照常（由手帶動），開關改成淡入淡出
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { Check, CircleCheck, Copy, X } from 'lucide-react';
import { track } from '../analytics';
import { SPRINGS, attachHorizontalDrag, createSpring, haptic, prefersReducedMotion, project, rubberband } from '../motion';

export default function ShoppingListDrawer({ isOpen, onClose, shoppingList }) {
  const [copied, setCopied] = useState(false);
  const [checkedItems, setCheckedItems] = useState({});
  const [mounted, setMounted] = useState(isOpen);
  const panelRef = useRef(null);
  const scrimRef = useRef(null);
  const springRef = useRef(null);
  const widthRef = useRef(448);
  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;

  if (isOpen && !mounted) setMounted(true);

  const paint = useCallback((x) => {
    const w = widthRef.current || 1;
    if (panelRef.current) panelRef.current.style.transform = `translate3d(${x}px,0,0)`;
    if (scrimRef.current) scrimRef.current.style.opacity = String(Math.max(0, Math.min(1, 1 - x / w)));
  }, []);

  // 收合到右邊，停下後才真正卸載並通知外層
  const dismiss = useCallback((velocity = 0) => {
    const spring = springRef.current;
    if (!spring) return;
    if (prefersReducedMotion()) {           // 減少動態效果：不滑動，淡出
      for (const el of [panelRef.current, scrimRef.current]) {
        if (el) { el.style.transition = 'opacity 180ms ease'; el.style.opacity = '0'; }
      }
      setTimeout(() => { setMounted(false); onCloseRef.current(); }, 180);
      return;
    }
    spring.to(widthRef.current, {
      velocity,
      config: Math.abs(velocity) > 300 ? SPRINGS.flick : SPRINGS.default,
      onRest: () => { setMounted(false); onCloseRef.current(); },
    });
  }, []);

  useLayoutEffect(() => {
    if (!mounted || !panelRef.current) return undefined;
    widthRef.current = panelRef.current.offsetWidth;
    if (!springRef.current) {
      springRef.current = createSpring(widthRef.current, paint);
      springRef.current.set(widthRef.current);   // 從畫面外開始
    }
    return undefined;
  }, [mounted, paint]);

  useEffect(() => {
    const spring = springRef.current;
    if (!mounted || !spring) return;
    if (isOpen) spring.to(0, { config: SPRINGS.move });
    else if (spring.target !== widthRef.current) dismiss();
  }, [isOpen, mounted, dismiss]);

  useEffect(() => () => springRef.current?.stop(), []);
  useEffect(() => { if (!mounted) springRef.current = null; }, [mounted]);

  // 拖曳關閉
  useEffect(() => {
    const panel = panelRef.current;
    if (!mounted || !panel) return undefined;
    let origin = 0;
    return attachHorizontalDrag(panel, {
      onStart: () => {
        springRef.current.stop();             // 抓住正在移動的抽屜：從畫面上的當前位置開始
        origin = springRef.current.value;
      },
      onMove: (dx) => {
        const x = origin + dx;
        springRef.current.set(x < 0 ? rubberband(x, widthRef.current) : x);
      },
      onEnd: (_dx, velocity) => {
        const x = springRef.current.value;
        const projected = x + project(velocity);
        // 速度夠快就看方向，否則看投射後的落點
        const close = Math.abs(velocity) > 300 ? velocity > 0 : projected > widthRef.current / 2;
        if (close) { haptic(); dismiss(velocity); }
        else springRef.current.to(0, { velocity, config: Math.abs(velocity) > 300 ? SPRINGS.flick : SPRINGS.default });
      },
    });
  }, [mounted, dismiss]);

  useEffect(() => {
    if (!mounted) return undefined;
    const onKey = (e) => { if (e.key === 'Escape') dismiss(); };
    window.addEventListener('keydown', onKey);
    panelRef.current?.focus({ preventScroll: true });
    return () => window.removeEventListener('keydown', onKey);
  }, [mounted, dismiss]);

  useEffect(() => { setCheckedItems({}); }, [shoppingList]);

  if (!mounted) return null;

  const toggleCheck = (itemName) => {
    setCheckedItems(prev => ({ ...prev, [itemName]: !prev[itemName] }));
  };

  const total = shoppingList.categories.reduce((n, c) => n + c.items.length, 0);
  const done = shoppingList.categories.reduce((n, c) => n + c.items.filter(i => checkedItems[i.name]).length, 0);

  const handleCopyMarkdown = () => {
    let md = '# 我的做飯購物清單\n\n';
    shoppingList.categories.forEach(cat => {
      md += `## ${cat.category}\n`;
      cat.items.forEach(item => {
        md += `- [ ] ${item.name} ${item.amount}${item.unit}${item.optional ? ' (可選)' : ''}\n`;
      });
      md += '\n';
    });
    navigator.clipboard.writeText(md);
    track('shopping_list_copy', { items: total });
    haptic();
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div ref={scrimRef} className="absolute inset-0 scrim" style={{ opacity: 0 }} onClick={() => dismiss()} />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-label="購物清單"
        tabIndex={-1}
        className={`relative w-full max-w-md h-full flex flex-col material-thick bg-slate-900 outline-none touch-pan-y will-change-transform ${prefersReducedMotion() ? 'fade-in' : ''}`}
        style={{ transform: 'translate3d(100%,0,0)' }}
      >
        {/* 抓握提示：左緣一條短把手，告訴使用者可以往右拉 */}
        <div className="absolute left-1.5 top-1/2 -translate-y-1/2 w-1 h-10 rounded-full bg-slate-500/40" aria-hidden="true" />

        <div className="px-6 pt-6 pb-4 flex items-start justify-between gap-3">
          <div>
            <h2 className="text-xl font-bold text-slate-100">購物清單</h2>
            <p className="text-xs text-slate-400 mt-1">
              {total ? `已買 ${done}/${total} · 依傳統市場動線排序` : shoppingList.summary}
            </p>
          </div>
          <button onClick={() => dismiss()} aria-label="關閉購物清單"
            className="w-9 h-9 -mr-1.5 rounded-full grid place-items-center bg-slate-800/70 hover:bg-slate-700 text-slate-300"><X className="size-4" /></button>
        </div>

        <div className="flex-1 overflow-y-auto px-6 pt-3 pb-6 space-y-6 scroll-edges">
          {shoppingList.categories.length === 0 ? (
            <div className="text-center text-slate-400 py-16">
              <CircleCheck className="size-10 mx-auto mb-3 text-emerald-400" strokeWidth={1.5} />
              庫存都夠，這次不用買東西
            </div>
          ) : (
            shoppingList.categories.map(cat => (
              <section key={cat.category}>
                <h3 className="text-xs font-semibold text-slate-400 mb-2">{cat.category}</h3>
                <div className="rounded-2xl bg-slate-950/50 divide-y divide-slate-800/70 overflow-hidden">
                  {cat.items.map((item) => {
                    const isChecked = !!checkedItems[item.name];
                    return (
                      <button
                        key={item.name}
                        type="button"
                        role="checkbox"
                        aria-checked={isChecked}
                        onClick={() => toggleCheck(item.name)}
                        className="w-full flex items-center justify-between gap-3 px-4 py-3 text-left hover:bg-slate-800/40 select-none active:scale-100"
                      >
                        <span className="flex items-center gap-3">
                          <span className={`w-5 h-5 rounded-full border-2 grid place-items-center ${
                            isChecked ? 'bg-emerald-500 border-emerald-500 text-on-accent' : 'border-slate-600'}`}>
                            {isChecked && <Check className="size-3" strokeWidth={3} />}
                          </span>
                          <span className={`text-[15px] ${isChecked ? 'line-through text-slate-500' : 'text-slate-200'}`}>{item.name}</span>
                        </span>
                        <span className="text-xs font-mono text-slate-400">
                          {item.amount}{item.unit}{item.optional && <span className="text-slate-500"> · 可選</span>}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </section>
            ))
          )}
        </div>

        <div className="p-4 pt-2">
          <button
            onClick={handleCopyMarkdown}
            className="w-full py-3.5 bg-emerald-500 hover:brightness-110 text-on-accent font-semibold rounded-2xl flex items-center justify-center gap-2"
          >
            {copied
              ? <><Check className="size-4" strokeWidth={2.25} />已複製，可以貼到 LINE</>
              : <><Copy className="size-4" strokeWidth={2} />複製清單（貼到 LINE）</>}
          </button>
        </div>
      </div>
    </div>
  );
}
