// 智能提示面板：临期提醒 / 反思记录 / 口感平衡 / 季节平替（来自推荐 _meta）
export default function InsightPanel({ meta }) {
  if (!meta) return null;
  const tips = [];

  // 临期食材提醒
  const urgent = meta.urgent_fridge || [];
  if (urgent.length) {
    tips.push({
      kind: 'urgent',
      icon: '⏰',
      text: `临期提醒：${urgent.map(u => `${u.name}（剩${u.days_left}天）`).join('、')}，优先安排！`,
      cls: 'bg-amber-500/10 border-amber-500/30 text-amber-300',
    });
  }

  // 反思记录（自动优化搭配）
  const refl = meta.reflections || [];
  if (refl.length) {
    tips.push({
      kind: 'refl',
      icon: '⚡',
      text: refl.join('；'),
      cls: 'bg-sky-500/10 border-sky-500/30 text-sky-300',
    });
  }

  // 口感平衡
  const tb = meta.texture_balance;
  if (tb && tb.note) {
    tips.push({
      kind: 'tb',
      icon: tb.ok ? '✅' : '⚠️',
      text: tb.note,
      cls: tb.ok ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300' : 'bg-amber-500/10 border-amber-500/30 text-amber-300',
    });
  }

  // 季节平替
  const seasonal = meta.seasonal || [];
  if (seasonal.length) {
    tips.push({
      kind: 'season',
      icon: '🍃',
      text: seasonal[0].hint,
      cls: 'bg-orange-500/10 border-orange-500/30 text-orange-300',
    });
  }

  // 环境快捷提示（工作日午间快手菜）
  const quick = meta.env_context?.quick_hint;
  if (quick) {
    tips.push({ kind: 'env', icon: '⏱', text: quick, cls: 'bg-slate-800/60 border-slate-700/60 text-slate-300' });
  }

  if (!tips.length) return null;
  return (
    <div className="space-y-2 mt-4">
      {tips.map((t, i) => (
        <div key={i} className={`text-xs px-3.5 py-2.5 rounded-xl border ${t.cls}`}>
          <span className="font-semibold">{t.icon} </span>{t.text}
        </div>
      ))}
    </div>
  );
}
