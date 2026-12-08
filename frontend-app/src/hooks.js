// 進出場共用 hook（搭配 index.css 的 .materialize / .scrim-fade / .toast）
import { useEffect, useLayoutEffect, useState } from 'react';

/**
 * 讓元件在關閉動畫跑完前保持掛載。回傳 [mounted, state]，state 給 data-state 用。
 * 關閉途中又打開：CSS transition 會從當前畫面值反轉，不會跳動（可中斷）。
 */
export function usePresence(open, exitMs = 320) {
  const [mounted, setMounted] = useState(open);
  const [state, setState] = useState(open ? 'open' : 'closed');
  useEffect(() => {
    if (open) {
      setMounted(true);
      // 先以 closed 畫一幀，下一幀才切 open，transition 才有起點
      let r2 = 0;
      const r1 = requestAnimationFrame(() => { r2 = requestAnimationFrame(() => setState('open')); });
      return () => { cancelAnimationFrame(r1); cancelAnimationFrame(r2); };
    }
    setState('closed');
    const t = setTimeout(() => setMounted(false), exitMs);
    return () => clearTimeout(t);
  }, [open, exitMs]);
  return [mounted, state];
}

/** 彈窗從觸發它的按鈕長出來：把 transform-origin 設在按鈕中心（相對於彈窗） */
export function useOriginFrom(panelRef, anchorRect, mounted) {
  useLayoutEffect(() => {
    const panel = panelRef.current;
    if (!mounted || !panel || !anchorRect) return;
    const p = panel.getBoundingClientRect();
    const x = anchorRect.left + anchorRect.width / 2 - p.left;
    const y = anchorRect.top + anchorRect.height / 2 - p.top;
    panel.style.transformOrigin = `${Math.round(x)}px ${Math.round(y)}px`;
  }, [panelRef, anchorRect, mounted]);
}
