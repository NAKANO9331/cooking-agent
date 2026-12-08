// 智慧提示面板：臨期提醒 / 反思記錄 / 口感平衡 / 季節平替（來自推薦 _meta）
import { AlarmClock, CircleCheck, Leaf, RefreshCw, Timer, TriangleAlert } from 'lucide-react';

export default function InsightPanel({ meta }) {
  if (!meta) return null;
  const tips = [];

  // 臨期食材提醒
  const urgent = meta.urgent_fridge || [];
  if (urgent.length) {
    tips.push({
      kind: 'urgent',
      icon: AlarmClock,
      text: `臨期提醒：${urgent.map(u => `${u.name}（剩${u.days_left}天）`).join('、')}，優先安排！`,
      cls: 'bg-amber-500/10 text-amber-300',
    });
  }

  // 反思記錄（自動最佳化搭配）
  const refl = meta.reflections || [];
  if (refl.length) {
    tips.push({
      kind: 'refl',
      icon: RefreshCw,
      text: refl.join('；'),
      cls: 'bg-sky-500/10 text-sky-300',
    });
  }

  // 口感平衡
  const tb = meta.texture_balance;
  if (tb && tb.note) {
    tips.push({
      kind: 'tb',
      icon: tb.ok ? CircleCheck : TriangleAlert,
      text: tb.note,
      cls: tb.ok ? 'bg-emerald-500/10 text-emerald-300' : 'bg-amber-500/10 text-amber-300',
    });
  }

  // 季節平替
  const seasonal = meta.seasonal || [];
  if (seasonal.length) {
    tips.push({
      kind: 'season',
      icon: Leaf,
      text: seasonal[0].hint,
      cls: 'bg-orange-500/10 text-orange-300',
    });
  }

  // 環境快捷提示（工作日午間快手菜）
  const quick = meta.env_context?.quick_hint;
  if (quick) {
    tips.push({ kind: 'env', icon: Timer, text: quick, cls: 'bg-slate-800/60 text-slate-300' });
  }

  if (!tips.length) return null;
  return (
    <div className="space-y-2 mt-4">
      {tips.map((t, i) => (
        <div key={i} className={`text-xs px-3.5 py-2.5 rounded-2xl flex items-start gap-2 ${t.cls}`}>
          <t.icon className="size-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
          <span>{t.text}</span>
        </div>
      ))}
    </div>
  );
}
