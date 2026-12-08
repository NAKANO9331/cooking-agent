// 對話助手：多輪對話 + 工具結果卡片 + 拍照 + 語音輸入/朗讀
// 後端記住整段對話（目前的 thread_id 存在瀏覽器），重新整理頁面也能接著聊；「紀錄」可切換過去的對話
// 回覆用串流（/api/chat/stream）一邊產生一邊顯示，可以按停止；回覆下方有快捷回覆，最後一輪可以重新產生或編輯
// 每則回覆可以評「有幫助／沒幫助」（沒幫助可選原因與留言）；隱私設定決定收集多少使用數據（見 ../analytics.js）
import { Fragment, useEffect, useRef, useState } from 'react';
import {
  ArrowLeftRight, ArrowUp, AudioLines, BookOpen, Camera, ChevronRight, Copy, History, LifeBuoy, Lock, Mic,
  Pencil, Plus, Refrigerator, RefreshCw, RotateCcw, ShoppingCart, Square, ThumbsDown, ThumbsUp, Trash2, TriangleAlert, Trophy, Undo2,
  Volume2, X,
} from 'lucide-react';
import { CatLogo } from './Doodles';
import { CONSENT_LEVELS, getConsent, hasChosenConsent, setConsent, track } from '../analytics';
import {
  addFridgeItem, api, deleteThread, getGreeting, listThreads, renameThread, rewindChat, streamChat,
} from '../api';
import { useOriginFrom, usePresence } from '../hooks';
import { prefersReducedMotion } from '../motion';
import { compressImage, createRecognizer, speak, speechSupported, stopSpeaking, ttsSupported } from '../media';
import RecipeCard from './RecipeCard';
import ThreadsPanel from './ThreadsPanel';
import MealPicker, { mealLabel, mealNow } from './MealPicker';
import VisionItemsEditor from './VisionItemsEditor';
import { mergeItems } from '../visionItems';
import { loadTaste } from '../taste';

const SUGGESTIONS = [
  '冰箱裡的東西可以煮什麼？',
  '20 分鐘內的晚餐，不要辣',
  '苦瓜怎麼處理才不苦？',
  '湯煮太鹹了怎麼辦',
  '我想做三杯雞，還缺什麼？',
];

const THREAD_KEY = 'cooking-chat-thread';

function newThreadId() {
  return 't' + Date.now().toString(36) + Math.random().toString(36).slice(2, 8);
}

function loadThreadId() {
  try {
    const saved = localStorage.getItem(THREAD_KEY);
    if (saved) return saved;
  } catch (e) { /* 無痕模式等情況：不記憶 */ }
  return newThreadId();
}

function saveThreadId(id) {
  try { localStorage.setItem(THREAD_KEY, id); } catch (e) { /* 忽略 */ }
}

// 極簡 Markdown：**粗體**、條列、編號、〔來源〕；不使用 innerHTML
function RichText({ text }) {
  const lines = (text || '').split('\n');
  const inline = (s) => s.split(/(\*\*[^*]+\*\*|〔\d+〕)/g).map((part, i) => {
    if (/^\*\*[^*]+\*\*$/.test(part)) return <strong key={i} className="text-slate-50">{part.slice(2, -2)}</strong>;
    if (/^〔\d+〕$/.test(part)) return <sup key={i} className="text-emerald-400 font-bold mx-0.5">{part}</sup>;
    return <Fragment key={i}>{part}</Fragment>;
  });
  return (
    <div className="space-y-1.5 leading-relaxed">
      {lines.map((line, i) => {
        const t = line.trim();
        if (!t) return null;
        const h = t.match(/^#{1,4}\s+(.*)/);
        if (h) return <div key={i} className="font-bold text-slate-100">{inline(h[1])}</div>;
        const b = t.match(/^[-*•]\s+(.*)/);
        if (b) return <div key={i} className="flex gap-2"><span className="text-emerald-400">•</span><span>{inline(b[1])}</span></div>;
        const n = t.match(/^(\d+)[.、)]\s*(.*)/);
        if (n) return <div key={i} className="flex gap-2"><span className="text-emerald-400 font-mono">{n[1]}.</span><span>{inline(n[2])}</span></div>;
        return <p key={i}>{inline(t)}</p>;
      })}
    </div>
  );
}

function Chip({ children, tone = 'slate' }) {
  const cls = {
    slate: 'bg-slate-800/70 text-slate-300',
    green: 'bg-emerald-500/10 text-emerald-300',
    amber: 'bg-amber-500/10 text-amber-300',
  }[tone];
  return <span className={`text-xs px-3 py-1.5 rounded-full ${cls}`}>{children}</span>;
}

// 對話裡的工具結果卡片：左上角的向量圖示讓不同類型的卡片一眼就分得出來
function CardBox({ icon: Icon, title, children, right }) {
  return (
    <div className="bg-slate-950/50 rounded-2xl p-4">
      <div className="flex items-center justify-between gap-3 mb-2.5">
        <div className="flex items-center gap-2 text-sm font-semibold text-slate-200">
          {Icon && <Icon className="size-4 shrink-0 text-slate-400" strokeWidth={1.75} />}
          {title}
        </div>
        {right}
      </div>
      {children}
    </div>
  );
}

const DOWN_TAGS = [
  ['bad_recommendation', '推薦不合適'],
  ['wrong_info', '步驟或資訊有誤'],
  ['dish_missing', '找不到想要的菜'],
  ['misunderstood', '沒聽懂我的意思'],
  ['too_slow', '回答太慢'],
  ['too_long', '太囉嗦'],
  ['other', '其他'],
];

// 回覆下方的「有幫助／沒幫助」：按沒幫助後展開原因與留言（可略過）
function FeedbackBar({ turnId, toast }) {
  const [rating, setRating] = useState(0);
  const [detailOpen, setDetailOpen] = useState(false);
  const [tags, setTags] = useState([]);
  const [comment, setComment] = useState('');

  const submit = async (value, extra = {}) => {
    try {
      await api('/api/feedback', { turn_id: turnId, rating: value, ...extra });
      return true;
    } catch (e) {
      toast?.('回饋送出失敗：' + e.message);
      return false;
    }
  };
  const vote = async (value) => {
    if (value === rating || !(await submit(value))) return;
    setRating(value);
    setDetailOpen(value === -1);
    if (value === 1) toast?.('謝謝回饋');
  };
  const sendDetail = async () => {
    if (await submit(-1, { tags, comment })) {
      setDetailOpen(false);
      toast?.('謝謝回饋，我們會改進');
    }
  };
  const toggleTag = (t) => setTags(cur => cur.includes(t) ? cur.filter(x => x !== t) : [...cur, t]);
  const btn = (active) => `h-8 w-8 rounded-full grid place-items-center ${active ? 'bg-slate-700/80 text-slate-100' : 'text-slate-500 hover:text-slate-200 hover:bg-slate-700/60'}`;

  return (
    <>
      <span className="inline-flex items-center gap-1 text-[13px]">
        <button onClick={() => vote(1)} title="有幫助" aria-label="有幫助" aria-pressed={rating === 1} className={btn(rating === 1)}>
          <ThumbsUp className="size-4" strokeWidth={1.75} fill={rating === 1 ? 'currentColor' : 'none'} fillOpacity={0.2} />
        </button>
        <button onClick={() => vote(-1)} title="沒幫助" aria-label="沒幫助" aria-pressed={rating === -1} className={btn(rating === -1)}>
          <ThumbsDown className="size-4" strokeWidth={1.75} fill={rating === -1 ? 'currentColor' : 'none'} fillOpacity={0.2} />
        </button>
      </span>
      {detailOpen && (
        <div className="basis-full mt-1 mb-1 bg-slate-950/50 rounded-2xl p-3 space-y-2.5 rise-in">
          <div className="text-xs text-slate-400">哪裡不好？（可複選，也可以直接略過）</div>
          <div className="flex flex-wrap gap-1.5">
            {DOWN_TAGS.map(([key, label]) => (
              <button key={key} onClick={() => toggleTag(key)}
                aria-pressed={tags.includes(key)}
                className={`text-xs h-8 px-3 rounded-full ${tags.includes(key)
                  ? 'bg-amber-500/20 text-amber-300'
                  : 'bg-slate-800/70 text-slate-300 hover:bg-slate-700/70'}`}>{label}</button>
            ))}
          </div>
          <textarea value={comment} onChange={e => setComment(e.target.value)} maxLength={500} rows={2}
            placeholder="想補充什麼嗎？（選填，請勿填寫個人資料）"
            className="w-full resize-none bg-slate-900/70 border border-slate-700/60 rounded-xl px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:outline-none focus:border-emerald-500/60" />
          <div className="flex justify-end gap-2">
            <button onClick={() => setDetailOpen(false)} className="h-8 px-3 rounded-full text-xs text-slate-400 hover:text-slate-200">略過</button>
            <button onClick={sendDetail} disabled={!tags.length && !comment.trim()}
              className="h-8 px-4 rounded-full bg-emerald-500 hover:brightness-110 disabled:opacity-40 text-on-accent text-xs font-semibold">送出</button>
          </div>
        </div>
      )}
    </>
  );
}

const CONSENT_OPTIONS = {
  none: ['不收集', '只保存你主動送出的「有幫助／沒幫助」回饋'],
  basic: ['匿名使用統計', '回應速度、用了哪些功能、哪些菜找不到；不含對話內容'],
  full: ['匿名統計＋對話內容', '另外保存對話原文，協助我們重現問題、改進回答'],
};

// 隱私設定：從「隱私」按鈕長出來的彈出視窗；不擋住對話，所以不加變暗遮罩，點外面或按 Esc 關閉
function PrivacyPanel({ open, consent, onChange, onDelete, onClose, anchorRef }) {
  const [mounted, state] = usePresence(open, 260);
  const panelRef = useRef(null);
  const [anchor, setAnchor] = useState(null);
  const [label, setLabel] = useState(null);   // 個人邀請碼的受測者編號（使用者測試時用來確認拿對碼）
  useEffect(() => {
    if (!open) return;
    setAnchor(anchorRef.current?.getBoundingClientRect() || null);
    api('/api/access', null, 'GET').then(r => setLabel(r.label || null)).catch(() => {});
  }, [open, anchorRef]);
  useOriginFrom(panelRef, anchor, mounted);
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    const onDown = (e) => {
      if (!panelRef.current?.contains(e.target) && !anchorRef.current?.contains(e.target)) onClose();
    };
    window.addEventListener('keydown', onKey);
    window.addEventListener('pointerdown', onDown);
    return () => { window.removeEventListener('keydown', onKey); window.removeEventListener('pointerdown', onDown); };
  }, [open, onClose, anchorRef]);
  if (!mounted) return null;
  return (
    <div ref={panelRef} role="dialog" aria-label="使用數據與隱私" data-state={state}
      className="materialize absolute z-20 right-3 top-14 w-[min(22rem,calc(100%-1.5rem))] material-thick bg-slate-900 rounded-3xl p-4 space-y-3 text-sm">
      <div>
        <div className="font-semibold text-slate-100">使用數據與隱私</div>
        <p className="text-xs text-slate-400 mt-1">用來改進推薦與回答品質，不用於廣告、不提供給第三方；資料會定期刪除，也可以隨時刪除。</p>
      </div>
      <div className="rounded-2xl bg-slate-950/50 divide-y divide-slate-800/70">
        {CONSENT_LEVELS.map(level => (
          <label key={level} className="flex gap-3 px-3.5 py-3 cursor-pointer">
            <input type="radio" name="analytics-consent" checked={consent === level} onChange={() => onChange(level)}
              className="accent-emerald-500 mt-1 w-4 h-4 shrink-0" />
            <span>
              <span className="text-slate-100">{CONSENT_OPTIONS[level][0]}</span>
              <span className="block text-xs text-slate-400 mt-0.5">{CONSENT_OPTIONS[level][1]}</span>
            </span>
          </label>
        ))}
      </div>
      <div className="flex items-center justify-between gap-2">
        <button onClick={onDelete} className="h-9 px-3 -ml-1 rounded-full text-xs text-red-400 hover:bg-red-500/10 inline-flex items-center gap-1.5"><Trash2 className="size-3.5" strokeWidth={1.75} />刪除我已被收集的資料</button>
        {label && <span className="text-xs text-slate-500">受測者編號 <b className="font-mono text-slate-300">{label}</b></span>}
      </div>
    </div>
  );
}

// active：這張卡片在最新一則回覆上、而且沒在等回覆（按鈕才可以點；舊的選項按鈕不再顯示）
function ToolCard({ card, ctx, active }) {
  const { type, data } = card;
  if (!data) return null;

  if (type === 'choices') {
    if (!active || !data.options?.length) return null;
    return (
      <div role="group" aria-label={data.question} className="flex flex-wrap gap-2">
        {data.options.map((o, k) => (
          <button key={o} onClick={() => ctx.choose(o, k)}
            className="text-sm px-4 h-10 rounded-full bg-emerald-500/15 text-emerald-200 ring-1 ring-emerald-500/30 hover:bg-emerald-500/25">
            {o}
          </button>
        ))}
      </div>
    );
  }

  if (type === 'recipes' || type === 'recipe_detail') {
    const list = data.matched_recipes || [];
    const notes = data._meta?.reflections || [];
    return (
      <div className="space-y-3">
        {notes.length > 0 && <div className="text-xs text-sky-300">自動調整：{notes.join('；')}</div>}
        {list.map(r => (
          <RecipeCard
            key={r.id}
            recipe={r}
            isSelected={false}
            selectLabel="列購物清單"
            onToggleSelect={() => ctx.send(`幫我把「${r.title}」（${r.id}）缺的食材列成購物清單`)}
            onCookStart={ctx.onCookStart}
          />
        ))}
        {active && type === 'recipes' && list.length > 0 && (
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label="選一道">
            <span className="text-xs text-slate-400 mr-1">決定好了？</span>
            {list.map(r => (
              <button key={r.id} onClick={() => ctx.pick(r)}
                className="text-sm px-4 h-9 rounded-full bg-emerald-500/15 text-emerald-200 ring-1 ring-emerald-500/30 hover:bg-emerald-500/25">
                就做{r.title}
              </button>
            ))}
            <button onClick={() => ctx.more(list)}
              className="text-sm px-4 h-9 rounded-full bg-slate-800/70 text-slate-300 hover:bg-slate-700/80 inline-flex items-center gap-1.5">
              <RefreshCw className="size-3.5" strokeWidth={1.75} />換一組
            </button>
          </div>
        )}
      </div>
    );
  }

  if (type === 'shopping_list') {
    return (
      <CardBox icon={ShoppingCart} title={data.summary}
        right={<button onClick={() => ctx.onOpenShoppingList(data)} className="h-8 px-3 -my-1 -mr-1.5 rounded-full text-xs font-semibold text-emerald-400 hover:bg-emerald-500/10 whitespace-nowrap inline-flex items-center gap-1">打開清單<ChevronRight className="size-3.5" /></button>}>
        <div className="flex flex-wrap gap-1.5">
          {data.categories.flatMap(c => c.items.map(it => (
            <Chip key={c.category + it.name}>{it.name} {it.amount}{it.unit}</Chip>
          )))}
          {!data.categories.length && <span className="text-xs text-emerald-400">庫存都夠，不用買</span>}
        </div>
      </CardBox>
    );
  }

  if (type === 'sources') {
    return (
      <details className="bg-slate-950/50 rounded-2xl px-4 py-3 group">
        <summary className="text-xs font-semibold text-slate-400 cursor-pointer select-none inline-flex items-center gap-1.5">
          <BookOpen className="size-3.5" strokeWidth={1.75} />參考來源（{data.length}）
        </summary>
        <div className="mt-2 space-y-2">
          {data.map((s, i) => (
            <div key={i} className="text-xs">
              <span className="text-emerald-400 font-bold">〔{i + 1}〕</span>
              <span className="text-slate-200 font-semibold">{s.title}</span>
              <span className="ml-1 text-[10px] text-slate-500">
                {{ knowledge: '廚藝知識', recipe: '食譜', substitution: '代換' }[s.type] || s.type}
              </span>
              <p className="text-slate-400 mt-0.5 line-clamp-3">{s.text}</p>
            </div>
          ))}
        </div>
      </details>
    );
  }

  if (type === 'rescue') {
    return (
      <CardBox icon={LifeBuoy} title="翻車救援">
        {data.map((r, i) => (
          <div key={i}>
            <div className="text-xs text-amber-300 mb-1.5">{r.problem}</div>
            <div className="flex flex-wrap gap-1.5">{r.fixes.map(f => <Chip key={f} tone="amber">{f}</Chip>)}</div>
          </div>
        ))}
      </CardBox>
    );
  }

  if (type === 'substitute') {
    return (
      <CardBox icon={ArrowLeftRight} title={`沒有${data.name}可以用`}>
        <div className="flex flex-wrap gap-1.5">
          {(data.substitutes || []).map(s => <Chip key={s} tone="green">{s}</Chip>)}
          {data.hint && <span className="text-xs text-slate-400">{data.hint}</span>}
        </div>
        {data.note && <p className="text-[11px] text-slate-500 mt-1.5">{data.note}</p>}
      </CardBox>
    );
  }

  if (type === 'fridge') {
    const items = data.items || [];
    return (
      <CardBox icon={Refrigerator} title={`冰箱現在 ${items.length} 種食材`}
        right={data.undo && <button onClick={ctx.undo} className="h-8 px-3 -my-1 -mr-1.5 rounded-full text-xs font-semibold text-emerald-400 hover:bg-emerald-500/10 whitespace-nowrap inline-flex items-center gap-1"><Undo2 className="size-3.5" />撤銷</button>}>
        <div className="flex flex-wrap gap-1.5">
          {items.map(it => {
            const left = it.expire_at ? Math.max(0, Math.ceil((it.expire_at - Date.now() / 1000) / 86400)) : null;
            return <Chip key={it.name} tone={left !== null && left <= 3 ? 'amber' : 'slate'}>{it.name} {it.amount}{it.unit}{left !== null ? ` · ${left}天` : ''}</Chip>;
          })}
          {!items.length && <span className="text-xs text-slate-500">空的</span>}
        </div>
      </CardBox>
    );
  }

  if (type === 'cook_report') {
    return (
      <CardBox icon={Trophy} title="烹飪戰報"
        right={data.undo && <button onClick={ctx.undo} className="h-8 px-3 -my-1 -mr-1.5 rounded-full text-xs font-semibold text-emerald-400 hover:bg-emerald-500/10 whitespace-nowrap inline-flex items-center gap-1"><Undo2 className="size-3.5" />撤銷扣庫存</button>}>
        <p className="text-sm text-slate-200">{data.cheer}</p>
      </CardBox>
    );
  }

  if (type === 'vision') {
    const items = data.items || [];
    return (
      <CardBox icon={Camera} title={`照片辨識到 ${mergeItems(items).length} 種食材`}>
        <p className="text-xs text-slate-400 -mt-1 mb-3">辨識可能有誤，物品、數量和到期日都可以直接改。放進冰箱後，我再用冰箱裡的食材幫你配菜</p>
        <VisionItemsEditor items={items} onConfirm={ctx.addToFridge} confirmLabel="放進冰箱並推薦" />
      </CardBox>
    );
  }
  return null;
}

const isPhotoMessage = (m) => !!m && (m.photo || (m.content || '').startsWith('[照片辨識]'));

// 「打字中」：還沒有文字時顯示跳動的點點與正在做的事（查食譜中…）
function Thinking({ label }) {
  return (
    <span className="inline-flex items-center gap-2.5 text-xs text-slate-400" role="status">
      <span className="flex gap-1">
        <span className="w-1.5 h-1.5 rounded-full bg-slate-400 animate-bounce" />
        <span className="w-1.5 h-1.5 rounded-full bg-slate-400 animate-bounce [animation-delay:120ms]" />
        <span className="w-1.5 h-1.5 rounded-full bg-slate-400 animate-bounce [animation-delay:240ms]" />
      </span>
      {label}
    </span>
  );
}

function ActionButton({ icon: Icon, label, onClick, text }) {
  return (
    <button onClick={onClick} aria-label={label} title={label}
      className="h-8 px-2.5 rounded-full text-xs text-slate-500 hover:bg-slate-700/60 hover:text-slate-200 inline-flex items-center gap-1.5">
      <Icon className="size-3.5" strokeWidth={1.75} />{text && <span>{text}</span>}
    </button>
  );
}

// 快捷回覆／建議問題：點一下就送出
function SuggestionChips({ items, onPick, className = '' }) {
  if (!items?.length) return null;
  return (
    <div className={`flex flex-wrap gap-2 ${className}`}>
      {items.map((s, k) => (
        <button key={s} onClick={() => onPick(s, k)}
          className="text-sm px-4 h-9 rounded-full bg-slate-800/70 text-slate-300 hover:bg-slate-700/80 hover:text-slate-100 border border-slate-700/40">
          {s}
        </button>
      ))}
    </div>
  );
}

// pendingPrompt：從首頁／冰箱頁帶過來要直接送出的一句話（對話紀錄載入後才送，送出後呼叫 onPromptUsed）
export default function ChatPanel({ onCookStart, onFridgeChange, onOpenShoppingList, toast, pendingPrompt, onPromptUsed }) {
  const [threadId, setThreadId] = useState(loadThreadId);
  const [messages, setMessages] = useState([]);
  const [historyReady, setHistoryReady] = useState(false);
  const [input, setInput] = useState('');
  const [meal, setMeal] = useState(mealNow);   // 這一餐（時段）：預設依現在時間，推薦時後端照餐別調整
  const [image, setImage] = useState(null);       // { b64, preview }
  const [sending, setSending] = useState(false);
  const [listening, setListening] = useState(false);
  const [autoSpeak, setAutoSpeak] = useState(false);
  const [consent, setConsentState] = useState(getConsent);
  const [showNotice, setShowNotice] = useState(() => !hasChosenConsent());
  const [privacyOpen, setPrivacyOpen] = useState(false);
  const [threadsOpen, setThreadsOpen] = useState(false);
  const [threads, setThreads] = useState([]);
  const [threadsLoading, setThreadsLoading] = useState(false);
  const [greeting, setGreeting] = useState(null);  // { text, suggestions }
  const [editText, setEditText] = useState(null);  // 編輯最後一則訊息中（null = 沒在編輯）
  const privacyBtnRef = useRef(null);
  const threadsBtnRef = useRef(null);
  const fileRef = useRef(null);
  const endRef = useRef(null);
  const recRef = useRef(null);
  const abortRef = useRef(null);
  const runRef = useRef(0);   // 切換對話時加一：舊對話還在串流的回覆不要寫進新對話
  // 語音對話：聽 → 送出 → 唸回覆 → 再聽…（voice：null | listening | thinking | speaking）
  const [voice, setVoice] = useState(null);
  const voiceRef = useRef(false);
  const missRef = useRef(0);     // 連續幾次沒聽到聲音
  const sendRef = useRef(null);  // 語音回呼裡用最新的 send / listen（避免拿到舊的 closure）
  const listenRef = useRef(null);

  useEffect(() => () => { voiceRef.current = false; recRef.current?.stop(); stopSpeaking(); }, []);

  useEffect(() => { saveThreadId(threadId); }, [threadId]);

  useEffect(() => {
    let cancelled = false;
    setHistoryReady(false);
    api(`/api/chat/${threadId}`, null, 'GET')
      .then(r => { if (!cancelled) setMessages(r.messages || []); })
      .catch(() => { /* 新對話或後端未啟動 */ })
      .finally(() => { if (!cancelled) setHistoryReady(true); });
    getGreeting()
      .then(g => { if (!cancelled) setGreeting(g); })
      .catch(() => { /* 退回固定的建議問題 */ });
    return () => { cancelled = true; };
  }, [threadId]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: prefersReducedMotion() ? 'auto' : 'smooth', block: 'end' });
  }, [messages, sending]);

  // 帶過來的一句話：等對話紀錄載入完再送（不然會被載入的紀錄蓋掉）
  useEffect(() => {
    if (!pendingPrompt || !historyReady || sending) return;
    onPromptUsed?.();
    sendRef.current?.(pendingPrompt, null);
  }, [pendingPrompt, historyReady, sending, onPromptUsed]);

  const loadThreads = async () => {
    setThreadsLoading(true);
    try {
      setThreads((await listThreads()).threads || []);
    } catch (e) { /* 列表載入失敗：保留舊的 */ } finally {
      setThreadsLoading(false);
    }
  };

  const send = async (text, img = image) => {
    const msg = (text ?? input).trim();
    if ((!msg && !img) || sending) return;
    setInput('');
    setImage(null);
    setEditText(null);
    stopSpeaking();
    const run = ++runRef.current;
    // 只改最後一則（串流中的助理回覆）；已經切到別的對話就不動
    const patch = (fn) => {
      if (runRef.current !== run) return;
      setMessages(ms => {
        const copy = ms.slice();
        copy[copy.length - 1] = { ...copy[copy.length - 1], ...fn(copy[copy.length - 1]) };
        return copy;
      });
    };
    setMessages(m => [...m,
      { role: 'user', content: msg || '（傳了一張照片）', preview: img?.preview, photo: !!img },
      { role: 'assistant', content: '', streaming: true, status: img ? '看照片中…' : '' }]);
    setSending(true);
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    let final = null;
    let aborted = false;
    try {
      await streamChat({ message: msg, thread_id: threadId, image_base64: img?.b64, meal }, {
        signal: ctrl.signal,
        onEvent: (event, data) => {
          // status：開始呼叫工具，之前串出的是開場白（「我查一下」），清掉等正式回覆
          if (event === 'status') patch(() => ({ status: data.label, content: '' }));
          else if (event === 'delta') patch(m => ({ content: m.content + data.text, status: '' }));
          else if (event === 'done') {
            final = data;
            patch(() => ({
              content: data.reply, cards: data.cards || [], turnId: data.turn_id,
              suggestions: data.suggestions || [], streaming: false, status: '',
            }));
          } else if (event === 'error') patch(() => ({ content: data.message, error: true, streaming: false, status: '' }));
        },
      });
      if (!final) patch(m => (m.error ? {} : { content: m.content || '連線中斷了，請再試一次', error: !m.content, stopped: !!m.content, streaming: false, status: '' }));
    } catch (e) {
      if (e.name === 'AbortError') {
        aborted = true;
        patch(() => ({ streaming: false, stopped: true, status: '' }));
        onFridgeChange?.();   // 停止前可能已經改了冰箱
      } else {
        patch(() => ({ content: e.message, error: true, streaming: false, status: '' }));
      }
    } finally {
      if (abortRef.current === ctrl) abortRef.current = null;
      setSending(false);
    }
    if (runRef.current !== run) return;
    if (voiceRef.current) {
      // 語音對話：唸完回覆就接著聽；有選項按鈕時把選項也唸出來
      const choices = (final?.cards || []).find(c => c.type === 'choices')?.data?.options;
      const sep = /[。！？!?.]$/.test((final?.reply || '').trim()) ? '' : '。';
      const say = final ? final.reply + (choices?.length ? `${sep}可以說：${choices.join('、')}` : '')
        : aborted ? '' : '抱歉，剛剛沒處理好，請再說一次';
      setVoice('speaking');
      speak(say, { onEnd: () => listenRef.current?.() });
    } else if (final && autoSpeak) {
      speak(final.reply);
    }
    if (!final) return;
    if ((final.cards || []).some(c => ['fridge', 'cook_report', 'vision'].includes(c.type))
      || (final.tools_used || []).some(t => ['update_fridge', 'mark_dish_cooked', 'undo_last_action'].includes(t))) {
      onFridgeChange?.();
    }
    if ((final.tools_used || []).includes('update_preferences')) loadTaste();   // 對話裡說了喜歡／不喜歡吃
    if (final.thread?.created && threadsOpen) loadThreads();
  };

  sendRef.current = send;

  // ---------- 語音對話 ----------
  const VOICE_EXIT = /^(結束|停止|停|不用了|掰掰|拜拜|結束對話|離開)[。！!.]?$/;
  const MAX_MISSES = 3;

  const endVoice = (reason = 'user') => {
    if (!voiceRef.current) return;
    voiceRef.current = false;
    setVoice(null);
    recRef.current?.stop();
    setListening(false);
    stopSpeaking();
    track('voice_chat_end', { reason });
  };

  const listen = () => {
    if (!voiceRef.current) return;
    let heard = false;
    const rec = createRecognizer({
      onResult: (text, isFinal) => {
        setInput(text);
        if (!isFinal || heard) return;
        heard = true;
        rec.stop();
        missRef.current = 0;
        if (VOICE_EXIT.test(text.trim())) {
          setInput('');
          endVoice('said_stop');
          speak('好，語音對話先結束');
          return;
        }
        setVoice('thinking');
        sendRef.current?.(text, null);
      },
      onEnd: () => {
        setListening(false);
        if (heard || !voiceRef.current) return;
        missRef.current += 1;     // 沒聽到聲音（或沒聽懂）：再聽一次，連續幾次就暫停
        if (missRef.current >= MAX_MISSES) {
          endVoice('silence');
          toast?.('一直沒聽到聲音，語音對話先暫停');
          return;
        }
        listenRef.current?.();
      },
    });
    if (!rec) { endVoice('unsupported'); return; }
    recRef.current = rec;
    setListening(true);
    setVoice('listening');
    try { rec.start(); } catch (e) { endVoice('error'); }
  };
  listenRef.current = listen;

  const toggleVoiceChat = () => {
    if (voiceRef.current) { endVoice('user'); return; }
    track('voice_chat_start');
    voiceRef.current = true;
    missRef.current = 0;
    stopSpeaking();
    recRef.current?.stop();
    setThreadsOpen(false);
    setPrivacyOpen(false);
    if (sending) setVoice('thinking'); else listen();
  };

  const stop = () => {
    track('stop_generation');
    abortRef.current?.abort();
  };

  // 最後一輪「重來」：後端撤回最後一則訊息與回覆，再用原文（重新產生）或改過的文字（編輯）送出
  const lastUserIndex = messages.findLastIndex(m => m.role === 'user');
  const canRedo = !sending && lastUserIndex >= 0 && !isPhotoMessage(messages[lastUserIndex]);
  const redo = async (newText) => {
    const prev = messages[lastUserIndex].content;
    try {
      await rewindChat(threadId, prev);
    } catch (e) { /* 409/404：上一次根本沒送到後端（例如被限流），直接重送即可 */ }
    setMessages(ms => ms.slice(0, lastUserIndex));
    send(newText ?? prev, null);
  };

  const copy = async (text) => {
    try {
      await navigator.clipboard.writeText(text);
      track('copy_reply');
      toast?.('已複製');
    } catch (e) {
      toast?.('複製失敗');
    }
  };

  const ctx = {
    send: (t) => send(t, null),
    choose: (option, index) => {
      track('choice_click', { index });
      send(option, null);
    },
    pick: (r) => {
      track('recipe_pick');
      send(`就做「${r.title}」（${r.id}），告訴我怎麼做`, null);
    },
    more: (list) => {
      track('recipe_more');
      send(`換一組，不要${list.map(r => `「${r.title}」`).join('')}`, null);
    },
    onCookStart,
    onOpenShoppingList: (data) => {
      track('shopping_list_open', { source: 'chat' });
      onOpenShoppingList(data);
    },
    undo: async () => {
      track('undo', { source: 'chat' });
      const u = await api('/api/undo', {});
      toast?.(u.message || '已撤銷');
      onFridgeChange?.();
    },
    addToFridge: async (items) => {
      track('vision_to_fridge', { count: items.length });
      for (const it of items) {
        try { await addFridgeItem(it); } catch (e) { /* 單項失敗略過 */ }
      }
      toast?.(`已放進冰箱 ${items.length} 種食材`);
      onFridgeChange?.();
      // 先放進冰箱，再請助理用冰箱裡的食材推薦（後端照片那一輪不會推薦）
      send('照片裡的食材已經放進冰箱了，請用冰箱裡的食材推薦菜色。', null);
    },
  };

  const pickImage = async (file) => {
    if (!file) return;
    try {
      const b64 = await compressImage(file);
      setImage({ b64, preview: `data:image/jpeg;base64,${b64}` });
    } catch (e) {
      toast?.('讀取圖片失敗');
    }
  };

  const toggleVoice = () => {
    if (listening) { recRef.current?.stop(); return; }
    const rec = createRecognizer({
      onResult: (text, isFinal) => {
        setInput(text);
        if (isFinal) { rec.stop(); send(text); }
      },
      onEnd: () => setListening(false),
    });
    if (!rec) return;
    track('voice_input');
    recRef.current = rec;
    setListening(true);
    rec.start();
  };

  const openThread = (id) => {
    endVoice('switch');
    runRef.current += 1;
    abortRef.current?.abort();
    stopSpeaking();
    setEditText(null);
    setMessages([]);
    setThreadId(id);
    setThreadsOpen(false);
  };

  const newChat = () => {
    track('new_chat');
    openThread(newThreadId());
  };

  const switchThread = (id) => {
    if (id === threadId) { setThreadsOpen(false); return; }
    track('thread_switch');
    openThread(id);
  };

  const rename = async (id, title) => {
    try {
      await renameThread(id, title);
      track('thread_rename');
      setThreads(ts => ts.map(t => (t.thread_id === id ? { ...t, title } : t)));
      return true;
    } catch (e) {
      toast?.('改名失敗：' + e.message);
      return false;
    }
  };

  const removeThread = async (t) => {
    if (!confirm(`刪除「${t.title}」這段對話嗎？刪除後無法復原。`)) return;
    try {
      await deleteThread(t.thread_id);
      track('thread_delete');
      setThreads(ts => ts.filter(x => x.thread_id !== t.thread_id));
      if (t.thread_id === threadId) openThread(newThreadId());
    } catch (e) {
      toast?.('刪除失敗：' + e.message);
    }
  };

  const toggleThreads = () => {
    const next = !threadsOpen;
    setThreadsOpen(next);
    if (next) { setPrivacyOpen(false); loadThreads(); }
  };

  const chooseConsent = (level) => {
    setConsent(level);
    setConsentState(level);
    setShowNotice(false);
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

  const headerBtn = (active) => `h-8 px-3 rounded-full inline-flex items-center gap-1.5 ${active ? 'bg-slate-800 text-slate-100' : 'text-slate-400 hover:bg-slate-800/70 hover:text-slate-200'}`;

  return (
    <section className="material rounded-3xl flex flex-col h-full min-h-[420px] relative">
      <div className="flex items-center justify-between gap-2 pl-5 pr-3 h-14 shrink-0">
        <h2 className="text-[15px] font-semibold text-slate-100 truncate">跟料理助理聊聊</h2>
        <div className="flex items-center gap-1 text-xs whitespace-nowrap">
          {ttsSupported && (
            <button onClick={() => { setAutoSpeak(v => !v); if (autoSpeak) stopSpeaking(); }} aria-pressed={autoSpeak}
              aria-label="自動朗讀回覆" title="自動朗讀回覆"
              className={`h-8 px-3 rounded-full inline-flex items-center gap-1.5 ${autoSpeak ? 'bg-emerald-500/15 text-emerald-300' : 'text-slate-400 hover:bg-slate-800/70 hover:text-slate-200'}`}>
              <Volume2 className="size-4" strokeWidth={1.75} /><span className="hidden sm:inline">自動朗讀</span>
            </button>
          )}
          {speechSupported && ttsSupported && (
            <button onClick={toggleVoiceChat} aria-pressed={!!voice} title="語音對話：說完自動回答、唸給你聽，再接著聽"
              aria-label={voice ? '結束語音對話' : '開始語音對話'}
              className={`h-8 px-3 rounded-full inline-flex items-center gap-1.5 ${voice ? 'bg-emerald-500/15 text-emerald-300' : 'text-slate-400 hover:bg-slate-800/70 hover:text-slate-200'}`}>
              <AudioLines className="size-4" strokeWidth={1.75} /><span className="hidden sm:inline">語音對話</span>
            </button>
          )}
          <button ref={threadsBtnRef} onClick={toggleThreads} aria-expanded={threadsOpen} title="對話紀錄"
            aria-label="對話紀錄" className={headerBtn(threadsOpen)}>
            <History className="size-4" strokeWidth={1.75} /><span className="hidden sm:inline">紀錄</span>
          </button>
          <button ref={privacyBtnRef} onClick={() => { setPrivacyOpen(o => !o); setThreadsOpen(false); }} aria-expanded={privacyOpen} title="使用數據與隱私"
            aria-label="隱私設定" className={headerBtn(privacyOpen)}><Lock className="size-3.5" strokeWidth={1.75} /><span className="hidden sm:inline">隱私</span></button>
          <button onClick={newChat} aria-label="開新對話" title="開新對話" className={headerBtn(false)}>
            <Plus className="size-4" strokeWidth={1.75} /><span className="hidden sm:inline">新對話</span>
          </button>
        </div>
      </div>

      <ThreadsPanel open={threadsOpen} threads={threads} loading={threadsLoading} currentId={threadId}
        onSelect={switchThread} onNew={newChat} onRename={rename} onDelete={removeThread}
        onClose={() => setThreadsOpen(false)} anchorRef={threadsBtnRef} />

      <PrivacyPanel open={privacyOpen} consent={consent} onChange={chooseConsent} onDelete={deleteMyData}
        anchorRef={privacyBtnRef}
        onClose={() => { setPrivacyOpen(false); if (!hasChosenConsent()) chooseConsent(consent); }} />

      {showNotice && !privacyOpen && (
        <div className="rise-in mx-3 mb-1 flex flex-wrap items-center gap-x-3 gap-y-1 bg-slate-800/60 rounded-2xl pl-4 pr-2 py-2 text-xs text-slate-300">
          <span className="flex-1 min-w-[12rem]">為了改進服務，我們會收集匿名使用統計（不含對話內容）。可隨時在「隱私」調整或刪除。</span>
          <span className="flex gap-1">
            <button onClick={() => setPrivacyOpen(true)} className="h-8 px-3 rounded-full text-slate-400 hover:text-slate-100">設定</button>
            <button onClick={() => chooseConsent('basic')} className="h-8 px-3.5 rounded-full bg-emerald-500 text-on-accent font-semibold">好</button>
          </span>
        </div>
      )}

      <div className="flex-1 min-h-0 overflow-y-auto px-4 py-4 space-y-5 scroll-edges">
        {messages.length === 0 && (
          <div className="text-center pt-8 rise-in">
            <div className="mx-auto mb-3 text-[var(--line)] grid place-items-center">
              <CatLogo className="size-16" title="大廚貓" />
            </div>
            <p className="text-xl title-hand text-slate-100 pl-[0.18em]">今天想煮什麼？</p>
            <p className="text-sm text-slate-400 mt-1.5 max-w-sm mx-auto">
              {greeting?.text || '說說冰箱有什麼、想吃什麼，或直接拍一張冰箱照片給我'}
            </p>
            <SuggestionChips className="justify-center mt-6 max-w-md mx-auto"
              items={greeting?.suggestions?.length ? greeting.suggestions : SUGGESTIONS}
              onPick={(s, idx) => { track(greeting ? 'greeting_click' : 'suggestion_click', { index: idx }); send(s, null); }} />
          </div>
        )}

        {messages.map((m, i) => {
          const isLast = i === messages.length - 1;
          if (m.role === 'user') {
            const editable = canRedo && i === lastUserIndex;
            const editing = editable && editText !== null;
            return (
              <div key={i} className="group flex flex-col items-end gap-1 rise-in">
                {editing ? (
                  <div className="w-full max-w-[85%] bg-slate-800/70 rounded-[22px] p-2.5 space-y-2">
                    <textarea value={editText} onChange={e => setEditText(e.target.value)} rows={2} autoFocus
                      aria-label="編輯訊息"
                      onKeyDown={e => {
                        if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing && editText.trim()) {
                          e.preventDefault(); track('edit_message'); redo(editText.trim());
                        }
                        if (e.key === 'Escape') setEditText(null);
                      }}
                      className="w-full resize-none bg-slate-950/60 rounded-2xl px-3.5 py-2 text-[15px] leading-6 text-slate-100 border border-slate-700/60 focus:outline-none focus:border-emerald-500/60" />
                    <div className="flex justify-end gap-2">
                      <button onClick={() => setEditText(null)} className="h-8 px-3 rounded-full text-xs text-slate-400 hover:text-slate-200">取消</button>
                      <button onClick={() => { track('edit_message'); redo(editText.trim()); }} disabled={!editText.trim()}
                        className="h-8 px-4 rounded-full bg-emerald-500 hover:brightness-110 disabled:opacity-40 text-on-accent text-xs font-semibold">送出</button>
                    </div>
                  </div>
                ) : (
                  <div className="max-w-[85%] bg-emerald-500 text-on-accent text-[15px] leading-relaxed px-4 py-2.5 rounded-[22px] rounded-br-md">
                    {m.preview && <img src={m.preview} alt="上傳的照片" className="rounded-xl mb-2 max-h-48" />}
                    <div className="whitespace-pre-wrap">{m.content.replace(/^\[照片辨識\][^\n]*\n?/, '')}</div>
                  </div>
                )}
                {editable && !editing && (
                  <span className="flex sm:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100 transition-opacity">
                    <ActionButton icon={Pencil} label="編輯這則訊息" text="編輯" onClick={() => setEditText(m.content)} />
                  </span>
                )}
              </div>
            );
          }
          const showActions = !m.streaming && !m.error && m.content;
          return (
            <div key={i} className="flex flex-col gap-3 max-w-[95%] rise-in">
              <div className={`text-[15px] px-4 py-3 rounded-[22px] rounded-bl-md ${m.error ? 'bg-red-500/10 text-red-300' : 'bg-slate-800/60 text-slate-200'}`}>
                {m.error ? (
                  <p className="flex items-start gap-2" role="alert"><TriangleAlert className="size-4 mt-1 shrink-0" strokeWidth={1.75} />{m.content}</p>
                ) : m.content ? (
                  <div aria-live={m.streaming ? 'polite' : undefined}>
                    <RichText text={m.content} />
                    {m.streaming && <span className="inline-block w-2 h-4 align-middle bg-emerald-400/80 animate-pulse rounded-sm" aria-hidden="true" />}
                  </div>
                ) : m.streaming ? (
                  <Thinking label={m.status || '想一下…'} />
                ) : m.stopped ? (
                  <p className="text-slate-500 text-sm">（已停止）</p>
                ) : null}
                {m.stopped && m.content && <p className="text-xs text-slate-500 mt-1.5">已停止</p>}
                {(showActions || (m.error && isLast && canRedo)) && (
                  <div className="mt-2 -mb-1 flex flex-wrap items-center gap-1">
                    {showActions && ttsSupported && (
                      <ActionButton icon={Volume2} label="朗讀這則回覆" text="朗讀" onClick={() => { track('tts_play'); speak(m.content); }} />
                    )}
                    {showActions && <ActionButton icon={Copy} label="複製這則回覆" onClick={() => copy(m.content)} />}
                    {isLast && canRedo && (
                      <ActionButton icon={RotateCcw} label={m.error ? '重試' : '重新產生回覆'} text={m.error ? '重試' : undefined}
                        onClick={() => { track('regenerate', { after_error: !!m.error }); redo(); }} />
                    )}
                    {showActions && m.turnId && <FeedbackBar turnId={m.turnId} toast={toast} />}
                  </div>
                )}
              </div>
              {(m.cards || []).map((c, j) => <ToolCard key={j} card={c} ctx={ctx} active={isLast && !sending} />)}
              {isLast && !sending && (
                <SuggestionChips items={m.suggestions}
                  onPick={(s, k) => { track('followup_click', { index: k }); send(s, null); }} />
              )}
            </div>
          );
        })}
        <div ref={endRef} />
      </div>

      <div className="shrink-0 p-3 pt-1">
        {voice && (
          <div className="rise-in mb-2 flex items-center gap-3 rounded-2xl bg-emerald-500/10 pl-4 pr-1.5 py-1.5 text-sm text-emerald-200" role="status" aria-live="polite">
            <span className="relative flex size-2.5 shrink-0">
              {voice === 'listening' && <span className="absolute inline-flex size-full rounded-full bg-emerald-400 opacity-75 animate-ping" />}
              <span className="relative inline-flex size-2.5 rounded-full bg-emerald-400" />
            </span>
            <span className="flex-1 min-w-0 truncate">
              {{ listening: '聆聽中，直接說就好', thinking: '想一下…', speaking: '回答中…' }[voice]}
              <span className="hidden sm:inline text-xs text-emerald-300/70 ml-2">說「結束」可以離開</span>
            </span>
            {voice === 'speaking' && (
              <button onClick={() => { stopSpeaking(); listen(); }}
                className="h-8 px-3 rounded-full text-xs font-semibold hover:bg-emerald-500/15 whitespace-nowrap">換我說</button>
            )}
            <button onClick={() => endVoice('user')}
              className="h-8 px-3 rounded-full text-xs text-emerald-300/80 hover:bg-emerald-500/15 whitespace-nowrap">結束</button>
          </div>
        )}
        {image && (
          <div className="flex items-center gap-2 mb-2 rise-in">
            <img src={image.preview} alt="待傳照片" className="h-14 rounded-xl" />
            <button onClick={() => setImage(null)} className="h-8 px-3 rounded-full text-xs text-slate-400 hover:text-red-400 inline-flex items-center gap-1"><X className="size-3.5" />移除</button>
          </div>
        )}
        <div className="flex flex-wrap items-center gap-2 mb-2">
          <MealPicker value={meal} onChange={(k) => { setMeal(k); track('meal_pick', { meal: k }); }} size="sm" />
          <button type="button" disabled={sending}
            onClick={() => { track('meal_quick', { meal }); send(`用冰箱裡剩下的食材做一份${mealLabel(meal)}`, null); }}
            className="h-8 px-3 rounded-full text-xs font-medium text-emerald-400 border border-emerald-500/40 hover:bg-emerald-500/10 disabled:opacity-40">
            用剩下的食材做{mealLabel(meal)}
          </button>
        </div>
        <div className="flex items-end gap-2">
          <input ref={fileRef} type="file" accept="image/*" capture="environment" className="hidden"
            onChange={e => { pickImage(e.target.files?.[0]); e.target.value = ''; }} />
          <button onClick={() => fileRef.current?.click()} title="拍照／上傳照片" aria-label="拍照或上傳照片"
            className="shrink-0 w-11 h-11 rounded-full bg-slate-800/80 hover:bg-slate-700 text-slate-300 grid place-items-center"><Camera className="size-5" strokeWidth={1.75} /></button>
          {speechSupported && (
            <button onClick={toggleVoice} disabled={!!voice} title="語音輸入" aria-label={listening ? '停止語音輸入' : '語音輸入'} aria-pressed={listening}
              className={`shrink-0 w-11 h-11 rounded-full grid place-items-center disabled:opacity-30 ${listening && !voice ? 'bg-red-500/20 text-red-300 ring-2 ring-red-500/50 animate-pulse' : 'bg-slate-800/80 hover:bg-slate-700 text-slate-300'}`}><Mic className="size-5" strokeWidth={1.75} /></button>
          )}
          <textarea
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }}
            rows={1}
            aria-label="訊息"
            placeholder={listening ? '聆聽中…' : voice ? '也可以直接打字' : '想吃什麼菜、冰箱有什麼都可以說'}
            className="flex-1 min-w-0 resize-none max-h-32 bg-slate-950/60 rounded-[22px] px-4 py-2.5 text-[15px] leading-6 text-slate-100 placeholder-slate-500 border border-slate-700/60 focus:outline-none focus:border-emerald-500/60"
          />
          {sending ? (
            <button onClick={stop} aria-label="停止回覆" title="停止回覆"
              className="shrink-0 w-11 h-11 rounded-full bg-slate-200 hover:bg-white text-slate-900 grid place-items-center"><Square className="size-4" fill="currentColor" strokeWidth={0} /></button>
          ) : (
            <button onClick={() => send()} disabled={!input.trim() && !image} aria-label="送出"
              className="shrink-0 w-11 h-11 rounded-full bg-emerald-500 hover:brightness-110 disabled:opacity-30 text-on-accent grid place-items-center"><ArrowUp className="size-5" strokeWidth={2.25} /></button>
          )}
        </div>
      </div>
    </section>
  );
}
