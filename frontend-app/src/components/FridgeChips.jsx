// 冰箱管理区：chips 样式 + 保质期倒计时
// 剩余天数以后端按食材类型算好的 expire_at 为准（FDA 保鲜期表）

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
        冰箱空空的 —— 推荐后食材会自动记进来 🧊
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
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl border text-xs font-medium shadow-inner transition group-hover:border-emerald-500/40 ${
                urgent
                  ? 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                  : 'bg-slate-950/60 text-slate-200 border-slate-800 hover:border-emerald-500/40'
              }`}
            >
              🧊 {it.name} <b className="text-emerald-400">{it.amount}{it.unit}</b>
              {left !== null && (
                <span className={`text-[10px] px-1.5 py-0.5 rounded font-mono ${urgent ? 'bg-amber-500/20 text-amber-300 border border-amber-500/30' : 'bg-emerald-500/10 text-emerald-400'}`}>
                  剩{left}天
                </span>
              )}
              <button
                onClick={() => onRemove(it.name)}
                className="ml-0.5 opacity-50 hover:opacity-100 text-slate-300"
                title="删除"
              >✕</button>
            </span>
          );
        })}
      </div>
      <button onClick={onClear} className="mt-2 text-[11px] text-slate-500 hover:text-red-400 transition">
        清空冰箱
      </button>
    </div>
  );
}
