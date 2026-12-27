// 主介面：首頁（塗鴉貓）→ 我的冰箱／食材錄入；底部上滑打開「問問大廚」（對話，點菜、選餐別都在裡面）。
// 左上角 Logo 打開選單：頁面、飲食習慣、設定
import { useCallback, useEffect, useRef, useState } from 'react';
import { ChevronLeft, MessageCircle, Plus, X } from 'lucide-react';
import { addFridgeItem, api, clearFridge, consume, getFridge, removeFridgeItem, undo } from './api';
import ShoppingListDrawer from './components/ShoppingListDrawer';
import FridgeChips from './components/FridgeChips';
import CookMode from './components/CookMode';
import EnvBar from './components/EnvBar';
import ChatPanel from './components/ChatPanel';
import AccessGate from './components/AccessGate';
import VisionItemsEditor from './components/VisionItemsEditor';
import BarcodeDialog from './components/BarcodeDialog';
import TasteDialog from './components/TasteDialog';
import HomePanel from './components/HomePanel';
import AddFoodDialog from './components/AddFoodDialog';
import ChatSheet from './components/ChatSheet';
import SideMenu from './components/SideMenu';
import { CatLogo } from './components/Doodles';
import { mealLabel, mealNow } from './components/MealPicker';
import { loadTaste } from './taste';
import { track } from './analytics';
import { useOriginFrom, usePresence } from './hooks';
import { createRecognizer, speak, speechSupported, stopSpeaking, ttsSupported } from './media';

export default function App() {
  const [fridge, setFridge] = useState([]);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [shoppingList, setShoppingList] = useState(null);
  const [toasts, setToasts] = useState([]);
  const [cookMode, setCookMode] = useState(null);
  const [currentStep, setCurrentStep] = useState(0);
  const [mode, setMode] = useState('home');       // 'home' 首頁 | 'fridge' 我的冰箱
  const [chatOpen, setChatOpen] = useState(false);   // 問問大廚（從底部滑出）
  const [menuOpen, setMenuOpen] = useState(false);
  const [settings, setSettings] = useState(loadSettings);
  const [chatPrompt, setChatPrompt] = useState(null);   // 帶進對話直接送出的一句話
  const [readAloud, setReadAloud] = useState(ttsSupported);
  const [voiceCtl, setVoiceCtl] = useState(false);
  const [replay, setReplay] = useState(0);
  const [visionOpen, setVisionOpen] = useState(false);
  const [visionItems, setVisionItems] = useState([]);
  const [visionLoading, setVisionLoading] = useState(false);
  const [visionMsg, setVisionMsg] = useState('');
  const [visionAnchor, setVisionAnchor] = useState(null);
  const [visionBatch, setVisionBatch] = useState(0);   // 每拍一張新照片，清單重新開始
  const [barcodeOpen, setBarcodeOpen] = useState(false);
  const [barcodeAnchor, setBarcodeAnchor] = useState(null);
  const [addOpen, setAddOpen] = useState(false);       // 食材錄入視窗
  const [addAnchor, setAddAnchor] = useState(null);
  const [tasteOpen, setTasteOpen] = useState(false);
  const [tasteAnchor, setTasteAnchor] = useState(null);
  const [gate, setGate] = useState('checking');   // 邀請碼：checking | needed | ok
  const fileRef = useRef(null);
  const meal = mealNow();

  // Toast：先標記 leaving 播放離場動畫，再移除
  const toastSeq = useRef(0);
  const dismissToast = useCallback((id) => {
    setToasts(prev => prev.map(t => (t.id === id ? { ...t, leaving: true } : t)));
    setTimeout(() => setToasts(prev => prev.filter(t => t.id !== id)), 320);
  }, []);
  const toast = useCallback((msg, action) => {
    const id = ++toastSeq.current;
    setToasts(prev => [...prev.slice(-2), { id, msg, action }]);   // 最多同時 3 則
    setTimeout(() => dismissToast(id), action ? 8000 : 2600);
  }, [dismissToast]);

  const loadFridge = useCallback(async () => {
    try {
      const r = await getFridge();
      setFridge(r.items || []);
      return r.items || [];
    } catch { return null; /* 冰箱載入失敗靜默 */ }
  }, []);

  // 公開測試：先確認需不需要邀請碼；任何 API 回「需要邀請碼」也會切回輸入畫面
  useEffect(() => {
    api('/api/access', null, 'GET')
      .then(r => setGate(r.required && !r.ok ? 'needed' : 'ok'))
      .catch(() => setGate('ok'));
    const onRequired = () => setGate('needed');
    window.addEventListener('access-required', onRequired);
    return () => window.removeEventListener('access-required', onRequired);
  }, []);

  useEffect(() => { if (gate === 'ok') { loadFridge(); loadTaste(); } }, [loadFridge, gate]);
  const closeTaste = useCallback(() => setTasteOpen(false), []);
  const promptUsed = useCallback(() => setChatPrompt(null), []);
  const closeChat = useCallback(() => setChatOpen(false), []);
  const closeMenu = useCallback(() => setMenuOpen(false), []);
  const updateSettings = (patch) => setSettings(s => { const next = { ...s, ...patch }; saveSettings(next); return next; });

  // 'chat' 是從底部滑出的面板，其他是頁面
  const goto = (m, prompt = null) => {
    if (m === 'chat') { setChatPrompt(prompt); setChatOpen(true); return; }
    setChatOpen(false);
    setMode(m);
    window.scrollTo({ top: 0 });
  };

  const handleVisionFile = async (file) => {
    if (!file) return;
    // 壓縮到合理尺寸再上傳
    const img = await createImageBitmap(file);
    const scale = Math.min(1, 1024 / Math.max(img.width, img.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(img.width * scale);
    canvas.height = Math.round(img.height * scale);
    const ctx = canvas.getContext('2d');
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    const b64 = canvas.toDataURL('image/jpeg', 0.85).split(',')[1];
    setVisionLoading(true);
    setVisionMsg('');
    try {
      const r = await api('/api/vision/ingredients', { image_base64: b64 });
      setVisionItems(r.items || []);
      setVisionBatch(b => b + 1);
      setVisionMsg(r.message || '');
    } catch (e) {
      setVisionMsg('辨識失敗：' + e.message);
    } finally {
      setVisionLoading(false);
    }
  };

  // 照片、條碼、手動輸入：使用者確認後放進冰箱
  const putIntoFridge = async (items, source) => {
    let ok = 0;
    for (const it of items) {
      if (it.name && it.name !== '未知食材') {
        try { await addFridgeItem(it); ok += 1; } catch { /* 單項失敗略過 */ }
      }
    }
    track(`${source}_to_fridge`, { count: ok });
    toast(`已放進冰箱 ${ok} 種食材`);
    loadFridge();
  };
  const confirmVision = async (items) => { await putIntoFridge(items, 'vision'); setVisionOpen(false); setVisionItems([]); };
  const confirmBarcode = async (items) => { await putIntoFridge(items, 'barcode'); setBarcodeOpen(false); };
  const confirmManual = async (items) => { await putIntoFridge(items, 'manual'); setAddOpen(false); };
  const closeBarcode = useCallback(() => setBarcodeOpen(false), []);
  const closeAdd = useCallback(() => setAddOpen(false), []);
  const openAdd = (e) => { setAddAnchor(e.currentTarget.getBoundingClientRect()); setAddOpen(true); };

  const handleFinishCook = async () => {
    const recipe = cookMode;
    // HITL：確認扣減庫存
    const spent = (recipe.ingredients_used || []).filter(i => i.is_existing).length;
    if (!confirm(`做完「${recipe.title}」了嗎？\n\n確認後將從冰箱釦減 ${spent} 種已有食材的用量（可撤銷）。`)) return;
    try {
      const r = await consume(recipe.id);
      track('cook_finish', { recipe_id: recipe.id });
      loadFridge();
      setCookMode(null);
      const spentCount = (r.consumed?.length || 0) + (r.removed?.length || 0);
      toast(`做完了！已扣減庫存（${spentCount} 種食材）`, {
        label: '撤銷',
        onClick: async () => {
          const u = await undo();
          loadFridge();
          toast(u.message || '已撤銷');
        },
      });
    } catch (e) {
      toast('扣減失敗：' + e.message);
    }
  };

  const startCook = (recipe) => {
    track('cook_start', { recipe_id: recipe.id });
    setCookMode(recipe);
    setCurrentStep(0);
  };

  // 做菜模式・朗讀當前步驟（手忙時不用看螢幕）
  useEffect(() => {
    if (!cookMode) { stopSpeaking(); return; }
    if (!readAloud) { stopSpeaking(); return; }
    const st = (cookMode.steps || [])[currentStep];
    if (st) speak(`第${currentStep + 1}步，${st.title || ''}。${st.instruction}${st.tip ? '。小撇步：' + st.tip : ''}`);
  }, [cookMode, currentStep, readAloud, replay]);

  // 做菜模式・語音控制：說「下一步 / 上一步 / 再說一次」（手沾滿麵粉也能翻頁）
  useEffect(() => {
    if (!cookMode || !voiceCtl) return undefined;
    let active = true;
    let rec = null;
    const n = (cookMode.steps || []).length;
    const listen = () => {
      rec = createRecognizer({
        continuous: true,
        onResult: (t) => {
          if (/下一步|下一個|好了|然後呢/.test(t)) setCurrentStep(x => Math.min(n - 1, x + 1));
          else if (/上一步|上一個|回去/.test(t)) setCurrentStep(x => Math.max(0, x - 1));
          else if (/重複|再說|再唸|再念/.test(t)) setReplay(x => x + 1);
        },
        onEnd: () => { if (active) setTimeout(listen, 300); },  // 瀏覽器會自動斷線，持續重啟
      });
      rec?.start();
    };
    listen();
    return () => { active = false; rec?.stop(); };
  }, [cookMode, voiceCtl]);

  if (gate === 'needed') return <AccessGate onPass={() => setGate('ok')} />;
  if (gate === 'checking') return <div className="min-h-dvh bg-slate-950" aria-busy="true" />;

  if (cookMode) {
    return (
      <>
        <CookMode
          recipe={cookMode}
          step={currentStep}
          onStep={setCurrentStep}
          onExit={() => setCookMode(null)}
          onFinish={handleFinishCook}
          readAloud={readAloud}
          onToggleReadAloud={() => setReadAloud(v => !v)}
          voiceCtl={voiceCtl}
          onToggleVoice={() => setVoiceCtl(v => !v)}
          ttsSupported={ttsSupported}
          speechSupported={speechSupported}
        />
        <Toasts toasts={toasts} dismiss={dismissToast} />
      </>
    );
  }

  const isHome = mode === 'home';

  return (
    <div className={`${isHome ? 'h-dvh flex flex-col overflow-hidden' : 'min-h-dvh'} bg-slate-950 text-slate-100 relative`}>
      {/* 頂部：左上角 Logo（戴廚師帽的貓，點了回首頁），右邊是環境資訊與口味 */}
      <header className="sticky top-0 z-30 shrink-0 material-chrome">
        <div className="max-w-2xl mx-auto px-4 pt-[max(0.5rem,env(safe-area-inset-top))] pb-1">
          <div className="h-12 flex items-center justify-between gap-3">
            <div className="flex items-center -ml-1">
              {!isHome && (
                <button type="button" onClick={() => goto('home')} aria-label="回首頁"
                  className="size-10 rounded-full grid place-items-center text-slate-300 hover:bg-slate-800/70">
                  <ChevronLeft className="size-5" strokeWidth={2} />
                </button>
              )}
              <button type="button" onClick={() => setMenuOpen(true)} aria-label="打開選單" aria-haspopup="dialog"
                className="p-1 rounded-full text-[var(--line)] hover:bg-slate-800/70">
                <CatLogo className="size-10" title="選單" />
              </button>
            </div>
            <EnvBar />
          </div>
        </div>
      </header>

      <main className={`relative max-w-2xl w-full mx-auto px-4 ${isHome ? 'flex-1 min-h-0 pt-1' : 'pt-3 pb-16'}`}>
      {isHome ? (
        <HomePanel meal={meal} fridge={fridge} onOpenFridge={() => goto('fridge')} onAddFood={openAdd} onOpenChat={() => goto('chat')} />
      ) : (
        <section className="rise-in material rounded-3xl p-5">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-baseline gap-2">
              <h2 className="text-lg title-hand text-slate-100">我的冰箱</h2>
              <span className="text-xs text-slate-500">{fridge.length} 種</span>
            </div>
            <button onClick={openAdd}
              className="h-9 px-3.5 bg-slate-800/80 hover:bg-slate-700 text-xs font-semibold text-slate-200 rounded-full inline-flex items-center gap-1.5"
            ><Plus className="size-4" strokeWidth={2} />食材錄入</button>
          </div>
          <FridgeChips
            items={fridge}
            onRemove={async (name) => { await removeFridgeItem(name); loadFridge(); toast(`已移除 ${name}`); }}
            onClear={async () => {
              // 可以撤銷的動作不跳確認框，改給「撤銷」
              await clearFridge(); loadFridge();
              toast('冰箱已清空', { label: '撤銷', onClick: async () => { const u = await undo(); loadFridge(); toast(u.message || '已撤銷'); } });
            }}
          />
          {fridge.length > 0 && (
            <button type="button" onClick={() => { track('meal_quick', { meal, from: 'fridge' }); goto('chat', `用冰箱裡剩下的食材做一份${mealLabel(meal)}`); }}
              className="mt-4 w-full h-12 bg-emerald-500 hover:brightness-110 text-on-accent font-semibold rounded-2xl inline-flex items-center justify-center gap-2">
              <MessageCircle className="size-5" strokeWidth={1.75} />用這些食材做{mealLabel(meal)}
            </button>
          )}
        </section>
      )}
      </main>

      <ChatSheet open={chatOpen} onClose={closeChat}>
        <ChatPanel
          onCookStart={(r) => { setChatOpen(false); startCook(r); }}
          onFridgeChange={loadFridge}
          onOpenShoppingList={(list) => { setShoppingList(list); setDrawerOpen(true); }}
          toast={toast}
          pendingPrompt={chatPrompt}
          onPromptUsed={promptUsed}
          autoSpeak={settings.autoSpeak}
          voiceMode={settings.voiceMode}
          onOpenSettings={() => setMenuOpen(true)}
        />
      </ChatSheet>

      <SideMenu open={menuOpen} onClose={closeMenu} mode={chatOpen ? 'chat' : mode} onNavigate={goto}
        onOpenTaste={(rect) => { setTasteAnchor(rect); setTasteOpen(true); }}
        settings={settings} onSettings={updateSettings} toast={toast}
        ttsSupported={ttsSupported} speechSupported={speechSupported} />

      {shoppingList && (
        <ShoppingListDrawer
          isOpen={drawerOpen}
          onClose={() => setDrawerOpen(false)}
          shoppingList={shoppingList}
        />
      )}

      <VisionDialog
        open={visionOpen}
        anchor={visionAnchor}
        onClose={() => setVisionOpen(false)}
        fileRef={fileRef}
        loading={visionLoading}
        message={visionMsg}
        items={visionItems}
        batch={visionBatch}
        onFile={handleVisionFile}
        onConfirm={confirmVision}
      />

      <AddFoodDialog open={addOpen} anchor={addAnchor} onClose={closeAdd}
        onPhoto={(rect) => { setVisionAnchor(rect); setVisionOpen(true); }}
        onBarcode={(rect) => { setBarcodeAnchor(rect); setBarcodeOpen(true); }}
        onManual={confirmManual} />

      <BarcodeDialog open={barcodeOpen} anchor={barcodeAnchor} onClose={closeBarcode} onConfirm={confirmBarcode} />

      <TasteDialog open={tasteOpen} anchor={tasteAnchor} onClose={closeTaste} toast={toast} />

      <Toasts toasts={toasts} dismiss={dismissToast} />
    </div>
  );
}

// 拍照辨識：從「拍照辨識」按鈕長出來的彈窗（模態任務 → 變暗遮罩）
function VisionDialog({ open, anchor, onClose, fileRef, loading, message, items, batch, onFile, onConfirm }) {
  const [mounted, state] = usePresence(open);
  const panelRef = useRef(null);
  useOriginFrom(panelRef, anchor, mounted);
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);
  if (!mounted) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 scrim scrim-fade" data-state={state} onClick={onClose} />
      <div ref={panelRef} role="dialog" aria-modal="true" aria-label="拍照辨識食材" data-state={state}
        className="materialize relative w-full max-w-md material-thick bg-slate-900 rounded-3xl p-5">
        <div className="flex items-start justify-between mb-4">
          <div>
            <h3 className="text-lg font-semibold text-slate-100">拍照辨識食材</h3>
            <p className="text-xs text-slate-400 mt-0.5">拍冰箱內部或一堆食材，辨識後可以先修改名稱、數量和到期日，再放進冰箱</p>
          </div>
          <button onClick={onClose} aria-label="關閉" className="w-9 h-9 -mr-1 rounded-full grid place-items-center bg-slate-800/70 hover:bg-slate-700 text-slate-300"><X className="size-4" /></button>
        </div>
        <input
          ref={fileRef}
          type="file"
          accept="image/*"
          capture="environment"
          className="hidden"
          onChange={e => { const f = e.target.files?.[0]; if (f) onFile(f); e.target.value = ''; }}
        />
        <button
          onClick={() => fileRef.current?.click()}
          disabled={loading}
          className="w-full h-12 bg-emerald-500 hover:brightness-110 disabled:opacity-50 text-on-accent font-semibold rounded-2xl"
        >
          {loading ? '辨識中…' : items.length ? '重新拍一張' : '選擇照片／拍攝'}
        </button>
        {message && <p className="text-xs text-slate-400 mt-3" role="status">{message}</p>}
        {items.length > 0 && (
          <div className="mt-4 max-h-[50vh] overflow-y-auto scroll-edges -mx-1 px-1 py-1">
            <VisionItemsEditor key={batch} items={items} onConfirm={onConfirm} confirmLabel="放進冰箱" />
          </div>
        )}
      </div>
    </div>
  );
}

// Toast：從上方滑入、往上方離開（同一條路徑）；帶操作的（例如撤銷）停留較久
function Toasts({ toasts, dismiss }) {
  return (
    <div className="fixed z-[60] top-[max(0.75rem,env(safe-area-inset-top))] left-1/2 -translate-x-1/2 w-[calc(100%-2rem)] max-w-sm flex flex-col items-center gap-2 pointer-events-none"
      role="status" aria-live="polite">
      {toasts.map(t => <ToastItem key={t.id} toast={t} dismiss={dismiss} />)}
    </div>
  );
}

function ToastItem({ toast, dismiss }) {
  const [, state] = usePresence(!toast.leaving);
  return (
    <div data-state={state}
      className="toast pointer-events-auto material-thick rounded-full pl-4 pr-1.5 py-1.5 min-h-11 text-sm text-slate-100 flex items-center gap-3 max-w-full">
      <span className="py-1 pr-2.5">{toast.msg}</span>
      {toast.action && (
        <button
          onClick={() => { toast.action.onClick(); dismiss(toast.id); }}
          className="h-8 px-3 bg-emerald-500 hover:brightness-110 text-on-accent text-xs font-semibold rounded-full whitespace-nowrap"
        >{toast.action.label}</button>
      )}
    </div>
  );
}

// 設定（自動朗讀、語音對話）存在這台裝置上
const SETTINGS_KEY = 'app-settings';
function loadSettings() {
  try { return { autoSpeak: false, voiceMode: false, ...JSON.parse(localStorage.getItem(SETTINGS_KEY) || '{}') }; } catch { return { autoSpeak: false, voiceMode: false }; }
}
function saveSettings(v) {
  try { localStorage.setItem(SETTINGS_KEY, JSON.stringify(v)); } catch { /* 無痕模式等：只在這次有效 */ }
}
