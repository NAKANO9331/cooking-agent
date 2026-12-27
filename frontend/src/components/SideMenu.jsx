// 左上角 Logo 打開的選單：頁面切換、飲食習慣（口味）、設定（自動朗讀、語音對話、使用數據與隱私）
import { useEffect, useState } from 'react';
import { ChevronRight, Heart, House, MessageCircle, Refrigerator, Trash2, X } from 'lucide-react';
import { usePresence } from '../hooks';
import { api } from '../api';
import { CONSENT_LEVELS, getConsent, setConsent } from '../analytics';
import { CatLogo } from './Doodles';

const CONSENT_OPTIONS = { none: '不收集', basic: '匿名使用統計', full: '匿名統計＋對話內容' };

export default function SideMenu({ open, onClose, mode, onNavigate, onOpenTaste, settings, onSettings, toast, ttsSupported, speechSupported }) {
  const [mounted, state] = usePresence(open, 280);
  const [consent, setConsentState] = useState(getConsent);
  const [label, setLabel] = useState(null);   // 個人邀請碼的受測者編號

  useEffect(() => {
    if (!open) return undefined;
    setConsentState(getConsent());
    api('/api/access', null, 'GET').then(r => setLabel(r.label || null)).catch(() => {});
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);
  if (!mounted) return null;

  const chooseConsent = (level) => {
    setConsent(level);
    setConsentState(level);
    window.dispatchEvent(new Event('consent-changed'));
  };
  const deleteMyData = async () => {
    if (!confirm('確定刪除我們收集到的你的使用數據與回饋嗎？（對話紀錄本身不受影響）')) return;
    try {
      const r = await api('/api/analytics/me', null, 'DELETE');
      const n = Object.values(r.deleted || {}).reduce((a, b) => a + b, 0);
      toast?.(`已刪除 ${n} 筆資料`);
    } catch (e) {
      toast?.('刪除失敗：' + e.message);
    }
  };

  const nav = [
    { key: 'home', Icon: House, label: '首頁' },
    { key: 'fridge', Icon: Refrigerator, label: '我的冰箱' },
    { key: 'chat', Icon: MessageCircle, label: '問問大廚' },
  ];

  return (
    <div className="fixed inset-0 z-50">
      <div className="absolute inset-0 scrim scrim-fade" data-state={state} onClick={onClose} />
      <aside role="dialog" aria-modal="true" aria-label="選單" data-state={state}
        className="side-menu absolute inset-y-0 left-0 w-[min(21rem,86vw)] bg-slate-950 border-r-[1.5px] border-[var(--line)]/15 shadow-2xl flex flex-col pt-[max(0.75rem,env(safe-area-inset-top))] pb-[max(1rem,env(safe-area-inset-bottom))]">
        <div className="flex items-center justify-between px-4 h-12">
          <span className="text-[var(--line)]"><CatLogo className="size-10" title="選單" /></span>
          <button onClick={onClose} aria-label="關閉選單" className="size-9 rounded-full grid place-items-center text-slate-400 hover:bg-slate-800/70"><X className="size-5" /></button>
        </div>

        <div className="flex-1 min-h-0 overflow-y-auto px-3 pb-2 space-y-3.5">
          <nav className="space-y-0.5 pt-1">
            {nav.map(({ key, Icon, label: text }) => (
              <button key={key} onClick={() => { onNavigate(key); onClose(); }} aria-current={mode === key ? 'page' : undefined}
                className={`w-full h-10 px-3 rounded-2xl flex items-center gap-3 text-[15px] ${mode === key ? 'bg-slate-800/80 text-slate-100 font-bold' : 'text-slate-300 hover:bg-slate-800/50'}`}>
                <Icon className="size-5" strokeWidth={1.75} />{text}
              </button>
            ))}
          </nav>

          <Section title="飲食習慣">
            <button onClick={(e) => { onOpenTaste(e.currentTarget.getBoundingClientRect()); onClose(); }}
              className="w-full h-11 px-3 flex items-center gap-3 text-left hover:bg-slate-800/40">
              <Heart className="size-5 text-emerald-400" strokeWidth={1.75} />
              <span className="flex-1 text-sm text-slate-100">喜歡／不喜歡吃</span>
              <ChevronRight className="size-4 text-slate-500" />
            </button>
          </Section>

          <Section title="設定">
            {ttsSupported && (
              <Toggle label="自動朗讀回覆" checked={settings.autoSpeak}
                onChange={(v) => onSettings({ autoSpeak: v })} />
            )}
            {speechSupported && ttsSupported && (
              <Toggle label="語音對話" checked={settings.voiceMode}
                onChange={(v) => onSettings({ voiceMode: v })} />
            )}
          </Section>

          <Section title="使用數據與隱私">
            {CONSENT_LEVELS.map(level => (
              <label key={level} className="flex items-center gap-3 px-3 h-11 cursor-pointer">
                <input type="radio" name="analytics-consent" checked={consent === level} onChange={() => chooseConsent(level)}
                  className="accent-emerald-500 size-4 shrink-0" />
                <span className="text-sm text-slate-100">{CONSENT_OPTIONS[level]}</span>
              </label>
            ))}
            <div className="flex items-center justify-between gap-2 px-1.5 py-1">
              <button onClick={deleteMyData} className="h-9 px-2.5 rounded-full text-xs text-red-400 hover:bg-red-500/10 inline-flex items-center gap-1.5">
                <Trash2 className="size-3.5" strokeWidth={1.75} />刪除已收集的資料
              </button>
              {label && <span className="text-[11px] text-slate-500 pr-2">受測者 <b className="text-slate-300">{label}</b></span>}
            </div>
          </Section>
        </div>
      </aside>
    </div>
  );
}

function Section({ title, children }) {
  return (
    <section>
      <h3 className="px-3 mb-1 text-xs tracking-widest text-slate-500">{title}</h3>
      <div className="rounded-2xl bg-slate-900 border border-[var(--line)]/10 overflow-hidden divide-y divide-[var(--line)]/10">{children}</div>
    </section>
  );
}

function Toggle({ label, checked, onChange }) {
  return (
    <label className="flex items-center gap-3 px-3 h-11 cursor-pointer">
      <span className="flex-1 text-sm text-slate-100">{label}</span>
      <input type="checkbox" role="switch" checked={checked} onChange={e => onChange(e.target.checked)} className="sr-only peer" />
      <span aria-hidden="true" className="relative w-11 h-6 shrink-0 rounded-full bg-slate-700 peer-checked:bg-emerald-500 transition-colors after:absolute after:top-0.5 after:left-0.5 after:size-5 after:rounded-full after:bg-white after:shadow after:transition-transform peer-checked:after:translate-x-5 peer-focus-visible:outline-2 peer-focus-visible:outline-emerald-500" />
    </label>
  );
}
