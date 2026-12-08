// 冰箱管理區：chips 樣式 + 保質期倒計時
import { X } from 'lucide-react';
// 剩餘天數以後端按食材型別算好的 expire_at 為準（FDA 保鮮期表）

function daysLeft(item) {
  const expire = item.expire_at;
  if (!expire) return null;
  const left = Math.ceil((expire - Date.now() / 1000) / 86400);
  return Math.max(left, 0);
}

export default function FridgeChips({ items, onRemove, onClear }) {
  if (!items.length) {
    return (
      <div className="text-xs text-slate-500 py-2">
        冰箱空空的，推薦後食材會自動記進來
      </div>
    );
  }
  return (
    <div>
      <div className="flex flex-wrap gap-1.5">
        {items.map(it => {
          const left = daysLeft(it);
          const urgent = left !== null && left <= 3;
          return (
          <span
              key={it.name}
              className={`flex items-center gap-1.5 pl-3 pr-1 py-1 rounded-full text-xs font-medium ${
                urgent ? 'bg-amber-500/15 text-amber-300' : 'bg-slate-950/50 text-slate-200'
              }`}
            >
              {it.name} <b className="text-emerald-400">{it.amount}{it.unit}</b>
              {left !== null && (
                <span className={`text-[10px] px-1.5 py-0.5 rounded-full font-mono ${urgent ? 'bg-amber-500/20 text-amber-300' : 'bg-emerald-500/10 text-emerald-400'}`}>
                  剩{left}天
                </span>
              )}
              <button
                onClick={() => onRemove(it.name)}
                className="w-6 h-6 rounded-full grid place-items-center opacity-60 hover:opacity-100 hover:bg-slate-700/60 text-slate-300"
                title="刪除" aria-label={`刪除${it.name}`}
              ><X className="size-3.5" /></button>
            </span>
          );
        })}
      </div>
      <button onClick={onClear} className="mt-3 h-8 px-3 -ml-3 rounded-full text-xs text-slate-500 hover:text-red-400 hover:bg-red-500/10">
        清空冰箱
      </button>
    </div>
  );
}
