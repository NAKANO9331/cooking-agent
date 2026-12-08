// 左上角 Logo 打開的選單：頁面切換、飲食習慣（口味）、設定（自動朗讀、語音對話、使用數據與隱私）
import { useEffect, useState } from 'react';
import { ChevronRight, Heart, House, MessageCircle, Refrigerator, Trash2, X } from 'lucide-react';
import { usePresence } from '../hooks';
import { api } from '../api';
import { CONSENT_LEVELS, getConsent, setConsent } from '../analytics';
import { CatLogo } from './Doodles';

const CONSENT_OPTIONS = {
  none: ['不收集', '只保存你主動送出的「有幫助／沒幫助」回饋'],
  basic: ['匿名使用統計', '回應速度、用了哪些功能、哪些菜找不到；不含對話內容'],
  full: ['匿名統計＋對話內容', '另外保存對話原文，協助我們重現問題、改進回答'],
};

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

        <div className="flex-1 min-h-0 overflow-y-auto px-3 pb-4 space-y-5">
          <nav className="space-y-0.5 pt-2">
            {nav.map(({ key, Icon, label: text }) => (
              <button key={key} onClick={() => { onNavigate(key); onClose(); }} aria-current={mode === key ? 'page' : undefined}
                className={`w-full h-11 px-3 rounded-2xl flex items-center gap-3 text-[15px] ${mode === key ? 'bg-slate-800/80 text-slate-100 font-bold' : 'text-slate-300 hover:bg-slate-800/50'}`}>
                <Icon className="size-5" strokeWidth={1.75} />{text}
              </button>
            ))}
          </nav>

          <Section title="飲食習慣">
            <button onClick={(e) => { onOpenTaste(e.currentTarget.getBoundingClientRect()); onClose(); }}
              className="w-full h-12 px-3 flex items-center gap-3 text-left hover:bg-slate-800/40">
              <Heart className="size-5 text-emerald-400" strokeWidth={1.75} />
              <span className="flex-1">
                <span className="block text-sm text-slate-100">喜歡／不喜歡吃</span>
                <span className="block text-[11px] text-slate-500">忌口、口味，推薦時會照著挑</span>
              </span>
              <ChevronRight className="size-4 text-slate-500" />
            </button>
          </Section>

          <Section title="設定">
            {ttsSupported && (
              <Toggle label="自動朗讀回覆" hint="大廚回答完會唸給你聽" checked={settings.autoSpeak}
                onChange={(v) => onSettings({ autoSpeak: v })} />
            )}
            {speechSupported && ttsSupported && (
              <Toggle label="語音對話" hint="麥克風改成連續對話：說完自動回答、唸出來，再接著聽" checked={settings.voiceMode}
                onChange={(v) => onSettings({ voiceMode: v })} />
            )}
          </Section>

          <Section title="使用數據與隱私">
            <p className="px-3 pt-2.5 text-[11px] text-slate-500">用來改進推薦與回答，不用於廣告、不提供給第三方，會定期刪除。</p>
            {CONSENT_LEVELS.map(level => (
              <label key={level} className="flex gap-3 px-3 py-2.5 cursor-pointer">
                <input type="radio" name="analytics-consent" checked={consent === level} onChange={() => chooseConsent(level)}
                  className="accent-emerald-500 mt-1 size-4 shrink-0" />
                <span>
                  <span className="text-sm text-slate-100">{CONSENT_OPTIONS[level][0]}</span>
                  <span className="block text-[11px] text-slate-500 mt-0.5">{CONSENT_OPTIONS[level][1]}</span>
                </span>
              </label>
            ))}
            <div className="flex items-center justify-between gap-2 px-1.5 py-1.5">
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
      <h3 className="px-3 mb-1.5 text-xs tracking-widest text-slate-500">{title}</h3>
      <div className="rounded-2xl bg-slate-900 border border-[var(--line)]/10 overflow-hidden divide-y divide-[var(--line)]/10">{children}</div>
    </section>
  );
}

function Toggle({ label, hint, checked, onChange }) {
  return (
    <label className="flex items-center gap-3 px-3 py-2.5 cursor-pointer">
      <span className="flex-1">
        <span className="block text-sm text-slate-100">{label}</span>
        <span className="block text-[11px] text-slate-500">{hint}</span>
      </span>
      <input type="checkbox" role="switch" checked={checked} onChange={e => onChange(e.target.checked)} className="sr-only peer" />
      <span aria-hidden="true" className="relative w-11 h-6 shrink-0 rounded-full bg-slate-700 peer-checked:bg-emerald-500 transition-colors after:absolute after:top-0.5 after:left-0.5 after:size-5 after:rounded-full after:bg-white after:shadow after:transition-transform peer-checked:after:translate-x-5 peer-focus-visible:outline-2 peer-focus-visible:outline-emerald-500" />
    </label>
  );
}
