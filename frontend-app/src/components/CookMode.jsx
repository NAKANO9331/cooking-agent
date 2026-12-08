// 做菜專注模式：大字、一次一步、可以左右滑動換步驟
// - 滑動 1:1 跟手，放開時依速度投射決定停在哪一步（一次最多換一步），第一步／最後一步有橡皮筋阻力
// - 按鈕與語音翻頁也走同一個彈簧，任何時候都能再抓住
// - 每一步的計時器各自保留狀態（滑去看下一步，上一步的計時不會停）
// - 減少動態效果：按鈕／語音換步驟不滑動、改淡入；手指拖曳照常
import { useEffect, useLayoutEffect, useRef } from 'react';
import { ChevronRight, Lightbulb, Mic, Volume2, X } from 'lucide-react';
import { SPRINGS, attachHorizontalDrag, createSpring, haptic, prefersReducedMotion, project, rubberband } from '../motion';
import KnowledgePanel from './KnowledgePanel';
import StepTimer from './StepTimer';

const PREP_KW = ['處理', '剝', '去蝦線', '洗', '切', '醃', '泡', '剁', '拍', '打蛋', '焯'];

function StepPager({ steps, index, onIndex }) {
  const viewportRef = useRef(null);
  const trackRef = useRef(null);
  const springRef = useRef(null);
  const widthRef = useRef(1);
  const indexRef = useRef(index);
  indexRef.current = index;
  const n = steps.length;

  useLayoutEffect(() => {
    const vp = viewportRef.current;
    widthRef.current = vp.offsetWidth || 1;
    const spring = createSpring(0, (x) => { trackRef.current.style.transform = `translate3d(${x}px,0,0)`; });
    spring.set(-indexRef.current * widthRef.current);
    springRef.current = spring;
    // 視窗大小改變（旋轉螢幕）：直接對齊到當前步驟
    const ro = new ResizeObserver(() => {
      const w = vp.offsetWidth || 1;
      if (w === widthRef.current) return;
      widthRef.current = w;
      spring.set(-indexRef.current * w);
    });
    ro.observe(vp);
    return () => { ro.disconnect(); spring.stop(); };
  }, []);

  useEffect(() => {
    const spring = springRef.current;
    const target = -index * widthRef.current;
    if (!spring || spring.target === target) return;
    if (prefersReducedMotion()) {
      viewportRef.current.animate?.([{ opacity: 0 }, { opacity: 1 }], { duration: 180, easing: 'ease' });
    }
    spring.to(target, { config: SPRINGS.move });   // 保留目前速度：按鈕連按也不會頓
  }, [index]);

  useEffect(() => {
    let origin = 0;
    let startIndex = 0;
    return attachHorizontalDrag(viewportRef.current, {
      enabled: () => n > 1,   // 拖曳由使用者的手帶動，減少動態效果時照常可用；放開後才改成直接到位＋淡入
      onStart: () => {
        springRef.current.stop();          // 從畫面上的當前位置接手
        origin = springRef.current.value;
        startIndex = indexRef.current;
      },
      onMove: (dx) => {
        const w = widthRef.current;
        const min = -(n - 1) * w;
        let x = origin + dx;
        if (x > 0) x = rubberband(x, w);
        else if (x < min) x = min + rubberband(x - min, w);
        springRef.current.set(x);
      },
      onEnd: (_dx, velocity) => {
        const w = widthRef.current;
        // 甩得夠快：看方向（velocity 的正負）；慢慢拖：看投射後最接近哪一步
        const projected = springRef.current.value + project(velocity);
        let next = Math.abs(velocity) > 300 ? startIndex - Math.sign(velocity) : Math.round(-projected / w);
        next = Math.max(startIndex - 1, Math.min(startIndex + 1, next));   // 甩再大力也只換一步
        next = Math.max(0, Math.min(n - 1, next));
        springRef.current.to(-next * w, { velocity, config: Math.abs(velocity) > 300 ? SPRINGS.flick : SPRINGS.move });
        if (next !== indexRef.current) { haptic(); onIndex(next); }
      },
    });
  }, [n, onIndex]);

  return (
    <div ref={viewportRef} className="relative overflow-hidden touch-pan-y select-none" aria-roledescription="輪播" aria-live="polite">
      <div ref={trackRef} className="flex will-change-transform">
        {steps.map((st, i) => {
          const isPrep = PREP_KW.some(k => (st.instruction || '').includes(k));
          return (
            <section key={i} inert={i !== index} aria-hidden={i !== index}
              aria-label={`第 ${i + 1} 步，共 ${n} 步`}
              className="w-full shrink-0 px-6 sm:px-10 py-8 flex flex-col items-center justify-center text-center">
              <div className="flex items-center gap-2 mb-4 text-xs font-semibold">
                <span className="text-slate-500">步驟 {i + 1}</span>
                {isPrep && <span className="px-2 py-0.5 rounded-full bg-sky-500/10 text-sky-400">備菜</span>}
              </div>
              <h2 className="display text-emerald-400 mb-4">{st.title || `第 ${i + 1} 步`}</h2>
              <p className="display-body text-slate-100 max-w-2xl">{st.instruction}</p>
              {st.tip && (
                <p className="mt-5 text-lg sm:text-xl leading-relaxed text-amber-300 max-w-xl flex items-start gap-2 text-left">
                  <Lightbulb className="size-5 mt-1 shrink-0" strokeWidth={1.75} aria-label="小撇步" />{st.tip}
                </p>
              )}
              {st.timer_seconds > 0 && <StepTimer initialSeconds={st.timer_seconds} />}
            </section>
          );
        })}
      </div>
    </div>
  );
}

export default function CookMode({
  recipe, step, onStep, onExit, onFinish,
  readAloud, onToggleReadAloud, voiceCtl, onToggleVoice, ttsSupported, speechSupported,
}) {
  const steps = recipe.steps || [];
  const isLast = step >= steps.length - 1;
  const toggle = (on, tone) => `h-9 px-3 rounded-full text-xs font-semibold inline-flex items-center gap-1.5 ${on
    ? tone === 'red' ? 'bg-red-500/15 text-red-300' : 'bg-emerald-500/15 text-emerald-300'
    : 'bg-slate-800/70 text-slate-400 hover:text-slate-200'}`;

  return (
    <div className="h-dvh flex flex-col bg-slate-950">
      {/* 頂部：怎麼離開（左）、在哪裡（中）、輔助功能（右） */}
      <header className="relative z-10 material-chrome">
        <div className="max-w-3xl mx-auto px-3 sm:px-4 h-14 grid grid-cols-[1fr_auto_1fr] items-center gap-2">
          <button onClick={onExit} className="justify-self-start h-9 px-3 rounded-full text-sm text-slate-300 hover:bg-slate-800/70 inline-flex items-center gap-1.5">
            <X className="size-4" />結束
          </button>
          <div className="text-center min-w-0">
            <h1 className="text-[15px] font-semibold text-slate-100 truncate">{recipe.title}</h1>
            <div className="text-[11px] text-slate-500 font-mono">第 {step + 1} / {steps.length} 步</div>
          </div>
          <div className="justify-self-end flex items-center gap-1.5">
            {ttsSupported && (
              <button onClick={onToggleReadAloud} aria-pressed={readAloud} title="朗讀每一步" className={toggle(readAloud)}>
                <Volume2 className="size-4" strokeWidth={1.75} /><span className="hidden sm:inline">朗讀</span>
              </button>
            )}
            {speechSupported && (
              <button onClick={onToggleVoice} aria-pressed={voiceCtl} title="說「下一步」「上一步」「再說一次」" className={toggle(voiceCtl, 'red')}>
                <Mic className="size-4" strokeWidth={1.75} /><span className="hidden sm:inline">{voiceCtl ? '聆聽中' : '語音翻頁'}</span>
              </button>
            )}
          </div>
        </div>
        {/* 進度：每一步一格，可以直接點 */}
        <div className="max-w-3xl mx-auto px-4 pb-2 flex gap-1" role="tablist" aria-label="步驟">
          {steps.map((_, i) => (
            <button key={i} role="tab" aria-selected={i === step} aria-label={`第 ${i + 1} 步`} onClick={() => onStep(i)}
              className="flex-1 h-4 grid items-center active:scale-100">
              <span className={`h-1 rounded-full transition-colors duration-300 ${i <= step ? 'bg-emerald-500' : 'bg-slate-700'}`} />
            </button>
          ))}
        </div>
      </header>

      <main className="flex-1 min-h-0 overflow-y-auto">
        <div className="min-h-full flex flex-col justify-center max-w-3xl mx-auto py-4">
          <StepPager steps={steps} index={step} onIndex={onStep} />
          <div className="px-6 flex justify-center"><KnowledgePanel recipe={recipe} /></div>
        </div>
      </main>

      {/* 底部：大按鈕放在拇指好按的位置 */}
      <footer className="material-chrome">
        <div className="max-w-3xl mx-auto px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] flex gap-3">
          <button onClick={() => onStep(Math.max(0, step - 1))} disabled={step === 0}
            className="flex-1 h-14 rounded-2xl bg-slate-800 text-slate-200 text-lg font-semibold disabled:opacity-30">
            上一步
          </button>
          <button onClick={() => (isLast ? onFinish() : onStep(step + 1))}
            className="flex-[2] h-14 rounded-2xl bg-emerald-500 hover:brightness-110 text-on-accent text-lg font-semibold inline-flex items-center justify-center gap-1">
            {isLast ? '完成' : <>下一步<ChevronRight className="size-5" strokeWidth={2.25} /></>}
          </button>
        </div>
        {steps.length > 1 && (
          <p className="pb-2 -mt-1 text-center text-[11px] text-slate-500 hidden pointer-coarse:block">也可以左右滑動換步驟</p>
        )}
      </footer>
    </div>
  );
}
