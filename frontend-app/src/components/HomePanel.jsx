// 首頁（手繪風）：依時段的招呼 → 塗鴉貓（點了隨機做一個動作）→ 左「我的冰箱」｜右「食材錄入」→ 底部上滑開「問問大廚」
import { useId, useRef, useState } from 'react';
import { ChevronUp } from 'lucide-react';
import { BasketDoodle, CatScene, FridgeDoodle } from './Doodles';
import { mealLabel } from './MealPicker';

const GREETING = {
  breakfast: 'GOOD MORNING',
  lunch: 'LUNCH TIME',
  dinner: 'DINNER TIME',
  late_night: 'MIDNIGHT SNACK',
};

const ACTIONS = ['hop', 'wiggle', 'hat'];
const daysLeft = (it) => (it.expire_at ? Math.ceil((it.expire_at - Date.now() / 1000) / 86400) : null);

export default function HomePanel({ meal, fridge, onOpenFridge, onAddFood, onOpenChat }) {
  const arcId = `arc-${useId().replace(/:/g, '')}`;
  const [act, setAct] = useState({ name: null, key: 0 });
  const timer = useRef(null);
  const last = useRef(null);
  const urgent = fridge.filter(it => { const d = daysLeft(it); return d !== null && d <= 3; }).length;

  // 點貓：隨機一個動作（不和上一次相同），播完回到待機
  const poke = () => {
    const choices = ACTIONS.filter(a => a !== last.current);
    const name = choices[Math.floor(Math.random() * choices.length)];
    last.current = name;
    setAct(a => ({ name, key: a.key + 1 }));
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setAct(a => ({ ...a, name: null })), 1100);
  };

  return (
    <div className="rise-in max-w-md mx-auto h-full flex flex-col">
      {/* 依時段的手寫招呼（弧形字） */}
      <svg viewBox="0 0 360 100" className="shrink-0 w-[96%] max-h-32 mx-auto -mb-2 block" role="img" aria-label={GREETING[meal] || 'HELLO'}>
        <defs><path id={arcId} d="M16 92 Q180 4 344 92" /></defs>
        <text className="font-display" fill="var(--line)" fontSize="52" textAnchor="middle">
          <textPath href={`#${arcId}`} startOffset="50%">{GREETING[meal] || 'HELLO'}</textPath>
        </text>
      </svg>
      <div className="shrink-0 flex justify-center">
        <span className="px-5 py-0.5 rounded-[50%] border-[1.5px] border-[var(--line)]/60 text-sm tracking-[0.25em] text-slate-300">
          {mealLabel(meal)}時間
        </span>
      </div>

      {/* 塗鴉貓：點一下隨機做一個動作 */}
      <div className="relative flex-1 min-h-[140px]">
        <button type="button" onClick={poke} aria-label="摸摸貓咪" className="block w-full h-full active:scale-100 cursor-pointer">
          <CatScene className="w-full h-full" action={act.name} actionKey={act.key} />
        </button>
      </div>

      {/* 左：我的冰箱｜右：食材錄入 */}
      <div className="shrink-0 grid grid-cols-[1fr_auto_1fr] items-stretch">
        <EntryButton onClick={onOpenFridge} icon={<FridgeDoodle className="size-14" />} title="我的冰箱" en="My Fridge"
          note={fridge.length ? `${fridge.length} 樣${urgent ? `・${urgent} 樣快過期` : ''}` : '還是空的'} urgent={urgent > 0} />
        <svg viewBox="0 0 6 120" className="w-1.5 h-full" preserveAspectRatio="none" aria-hidden="true">
          <path d="M3 6 C 4 40, 2 80, 3 114" stroke="var(--line)" strokeWidth="2" strokeLinecap="round" fill="none" />
        </svg>
        <EntryButton onClick={onAddFood} icon={<BasketDoodle className="size-14" />} title="食材錄入" en="Add Food" note="拍照・條碼・手動" />
      </div>

      <ChefPeek onOpen={onOpenChat} />
    </div>
  );
}

// 底部的「問問大廚」：往上滑（或點一下）打開對話
function ChefPeek({ onOpen }) {
  const start = useRef(null);
  const moved = useRef(false);
  const [lift, setLift] = useState(0);
  const onDown = (e) => { start.current = e.clientY; moved.current = false; e.currentTarget.setPointerCapture?.(e.pointerId); };
  const onMove = (e) => {
    if (start.current === null) return;
    const d = Math.max(0, Math.min(60, start.current - e.clientY));
    if (d > 4) moved.current = true;
    setLift(d);
  };
  const onUp = () => {
    if (start.current === null) return;
    const opened = lift > 30;
    start.current = null;
    setLift(0);
    if (opened) onOpen();
  };
  return (
    <button type="button" onClick={() => { if (!moved.current) onOpen(); }}
      onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerCancel={onUp}
      aria-label="問問大廚：往上滑或點一下開始對話"
      style={{ transform: `translateY(${-lift}px)`, touchAction: 'none' }}
      className="shrink-0 mt-3 -mx-4 w-[calc(100%+2rem)] rounded-t-[28px] bg-[var(--line)] text-[#fdf3e1] pt-2 pb-[max(0.9rem,env(safe-area-inset-bottom))] px-6 transition-transform duration-150 active:scale-100">
      <span aria-hidden="true" className="block mx-auto w-10 h-1.5 rounded-full bg-[#fdf3e1]/40" />
      <span className="mt-2 flex items-center justify-between gap-3">
        <span className="text-left">
          <span className="block text-xl title-hand">問問大廚</span>
          <span className="block font-hand text-xl leading-none">Ask the Chef</span>
        </span>
        <span className="flex flex-col items-center text-xs opacity-80">
          <ChevronUp className="size-5 animate-bounce" strokeWidth={2} />上滑開始
        </span>
      </span>
    </button>
  );
}

function EntryButton({ onClick, icon, title, en, note, urgent }) {
  return (
    <button type="button" onClick={onClick}
      className="group flex flex-col items-center gap-0.5 py-2 rounded-3xl hover:bg-slate-900/60 active:scale-[0.98]">
      <span className="transition-transform group-hover:-rotate-3 group-hover:-translate-y-0.5">{icon}</span>
      <span className="text-xl title-hand text-slate-100 pl-[0.18em]">{title}</span>
      <span className="font-hand text-lg leading-none text-slate-300">{en}</span>
      <span className={`text-xs mt-1 ${urgent ? 'text-amber-400' : 'text-slate-500'}`}>{note}</span>
    </button>
  );
}
