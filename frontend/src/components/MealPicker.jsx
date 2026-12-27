// 時段（餐別）選擇：早餐／午餐／晚餐／宵夜。預設依現在時間，使用者可以改
// 後端依餐別調整推薦：宵夜 20 分鐘內、清淡少量、只用冰箱現有食材；早餐 15 分鐘內…（見 app/recommend/meals.py）
import { Moon, Soup, Sun, Sunrise } from 'lucide-react';

export const MEALS = [
  { key: 'breakfast', label: '早餐', Icon: Sunrise },
  { key: 'lunch', label: '午餐', Icon: Sun },
  { key: 'dinner', label: '晚餐', Icon: Soup },
  { key: 'late_night', label: '宵夜', Icon: Moon },
];

// 與後端 envtools 的時段一致：<6 深夜、<10 早晨、<14 中午、<21 下午／晚上、其餘夜間
export function mealNow(date = new Date()) {
  const h = date.getHours();
  if (h < 6) return 'late_night';
  if (h < 10) return 'breakfast';
  if (h < 14) return 'lunch';
  if (h < 21) return 'dinner';
  return 'late_night';
}

export const mealLabel = (key) => MEALS.find(m => m.key === key)?.label || '';

export default function MealPicker({ value, onChange, size = 'md', className = '' }) {
  const now = mealNow();
  const h = size === 'sm' ? 'h-8 px-3 text-xs gap-1' : 'h-10 px-4 text-sm gap-1.5';
  return (
    <div role="radiogroup" aria-label="這一餐" className={`flex flex-wrap items-center gap-1.5 ${className}`}>
      {MEALS.map(({ key, label, Icon }) => {
        const on = value === key;
        return (
          <button key={key} type="button" role="radio" aria-checked={on} onClick={() => onChange(key)}
            title={key === now ? `${label}（現在的時段）` : label}
            className={`${h} rounded-full inline-flex items-center font-medium border transition-colors ${on
              ? 'bg-emerald-500 text-on-accent border-emerald-500'
              : 'bg-slate-800/60 text-slate-300 border-slate-700/50 hover:bg-slate-700/70'}`}>
            <Icon className={size === 'sm' ? 'size-3.5' : 'size-4'} strokeWidth={1.75} />
            {label}
            {key === now && !on && <span className="size-1.5 rounded-full bg-emerald-400" aria-hidden="true" />}
          </button>
        );
      })}
    </div>
  );
}
