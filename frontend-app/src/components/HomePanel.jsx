// 首頁（手繪風）：依時段的招呼 → 橘貓主插圖 → 左「我的冰箱」｜右「食材錄入」→ 咖啡色橫幅「問問大廚貓」
import { useId, useState } from 'react';
import { BasketDoodle, CatScene, ChefHatDoodle, FridgeDoodle } from './Doodles';
import { mealLabel } from './MealPicker';

const GREETING = {
  breakfast: 'GOOD MORNING',
  lunch: 'LUNCH TIME',
  dinner: 'DINNER TIME',
  late_night: 'MIDNIGHT SNACK',
};

const daysLeft = (it) => (it.expire_at ? Math.ceil((it.expire_at - Date.now() / 1000) / 86400) : null);

// 依冰箱與時段，點貓時說的話
function catLines(fridge, meal) {
  const label = mealLabel(meal);
  const urgent = fridge.filter(it => { const d = daysLeft(it); return d !== null && d <= 3; });
  const lines = ['喵～今天想吃什麼？', `${label}交給我吧！`];
  if (!fridge.length) lines.push('冰箱空空的，先把食材放進來喵');
  else lines.push(`冰箱裡還有 ${fridge.length} 樣食材喔`);
  if (urgent.length) lines.push(`${urgent[0].name}快過期了，先吃掉它！`);
  if (meal === 'late_night') lines.push('宵夜吃清淡一點，好睡喵～');
  return lines;
}

export default function HomePanel({ meal, fridge, onOpenFridge, onAddFood, onOpenChat }) {
  const arcId = `arc-${useId().replace(/:/g, '')}`;
  const [hop, setHop] = useState(false);
  const [line, setLine] = useState(null);
  const urgent = fridge.filter(it => { const d = daysLeft(it); return d !== null && d <= 3; }).length;

  const poke = () => {
    const lines = catLines(fridge, meal);
    setLine(prev => {
      const choices = lines.filter(l => l !== prev);
      return choices[Math.floor(Math.random() * choices.length)] || lines[0];
    });
    setHop(true);
  };

  return (
    <div className="rise-in max-w-md mx-auto h-full flex flex-col">
      {/* 依時段的手寫招呼（弧形字） */}
      <svg viewBox="0 0 360 96" className="shrink-0 w-[78%] max-h-20 mx-auto -mb-3 block" role="img" aria-label={GREETING[meal] || 'HELLO'}>
        <defs><path id={arcId} d="M28 86 Q180 6 332 86" /></defs>
        <text className="font-display" fill="var(--line)" fontSize="44" textAnchor="middle">
          <textPath href={`#${arcId}`} startOffset="50%">{GREETING[meal] || 'HELLO'}</textPath>
        </text>
      </svg>
      <div className="shrink-0 flex justify-center">
        <span className="px-4 py-0.5 rounded-[50%] border-[1.5px] border-[var(--line)]/60 text-xs tracking-[0.25em] text-slate-300">
          {mealLabel(meal)}時間
        </span>
      </div>

      {/* 橘貓：點一下會跳、說話 */}
      <div className="relative flex-1 min-h-[140px]">
        {line && (
          <div key={line} className="bubble-pop absolute left-1/2 top-0 z-10 px-3.5 py-1.5 rounded-2xl bg-slate-900 border-2 border-[var(--line)] text-sm text-slate-100 whitespace-nowrap shadow-sm"
            role="status">
            {line}
            <span aria-hidden="true" className="absolute left-5 -bottom-[7px] size-3 rotate-45 bg-slate-900 border-r-2 border-b-2 border-[var(--line)]" />
          </div>
        )}
        <button type="button" onClick={poke} aria-label="摸摸貓咪" className="block w-full h-full active:scale-100 cursor-pointer">
          <CatScene className="w-full h-full" hop={hop} onAnimationEnd={() => setHop(false)} />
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

      {/* 咖啡色橫幅：對話 */}
      <button type="button" onClick={onOpenChat}
        className="shrink-0 mt-3 w-full text-left rounded-[28px_28px_28px_8px] bg-[var(--line)] text-[#fdf3e1] px-6 py-3.5 flex items-center justify-between gap-3 hover:brightness-110">
        <span>
          <span className="block text-xl title-hand">問問大廚貓</span>
          <span className="block font-hand text-2xl -mt-0.5">Ask the Chef</span>
          <span className="block text-xs mt-1 tracking-wider opacity-90">&lt;點菜、配{mealLabel(meal)}，都問我&gt;</span>
        </span>
        <ChefHatDoodle className="size-14 shrink-0" />
      </button>
    </div>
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
