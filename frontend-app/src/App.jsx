// 主介面：輸入 → 推薦（骨架屏）→ 選菜 → 購物清單抽屜 + Toast
import { useCallback, useEffect, useRef, useState } from 'react';
import { Heart, House, MessageCircle, Plus, Refrigerator, ShoppingCart, UtensilsCrossed, X } from 'lucide-react';
import { addFridgeItem, api, clearFridge, consume, generateShoppingList, getFridge, recommend, removeFridgeItem, specify, undo } from './api';
import RecipeCard from './components/RecipeCard';
import ShoppingListDrawer from './components/ShoppingListDrawer';
import FridgeChips from './components/FridgeChips';
import PrepPanel from './components/PrepPanel';
import RescueTool from './components/RescueTool';
import CookMode from './components/CookMode';
import HomePanel from './components/HomePanel';
import AddFoodDialog from './components/AddFoodDialog';
import { CatLogo } from './components/Doodles';
import EnvBar from './components/EnvBar';
import InsightPanel from './components/InsightPanel';
import ChatPanel from './components/ChatPanel';
import AccessGate from './components/AccessGate';
import VisionItemsEditor from './components/VisionItemsEditor';
import BarcodeDialog from './components/BarcodeDialog';
import TasteDialog from './components/TasteDialog';
import MealPicker, { mealLabel, mealNow } from './components/MealPicker';
import { loadTaste } from './taste';
import { track } from './analytics';
import { useOriginFrom, usePresence } from './hooks';
import { createRecognizer, speak, speechSupported, stopSpeaking, ttsSupported } from './media';

export default function App() {
  const [fridge, setFridge] = useState([]);
  const [recipes, setRecipes] = useState([]);
  const [summary, setSummary] = useState('');
  const [recMeta, setRecMeta] = useState(null);
  const [loading, setLoading] = useState(false);
  const [selectedIds, setSelectedIds] = useState({});
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [shoppingList, setShoppingList] = useState(null);
  const [toasts, setToasts] = useState([]);
  const [cookMode, setCookMode] = useState(null);
  const [currentStep, setCurrentStep] = useState(0);
  const [mode, setMode] = useState('home');       // 'home' 首頁 | 'chat' 對話助手 | 'stock' 我的冰箱 | 'specify' 指定點菜
  const [readAloud, setReadAloud] = useState(ttsSupported);
  const [voiceCtl, setVoiceCtl] = useState(false);
  const [replay, setReplay] = useState(0);
  const [specifyInput, setSpecifyInput] = useState('');
  const [specifyLoading, setSpecifyLoading] = useState(false);
  const [specifyMissing, setSpecifyMissing] = useState([]);
  const [specifyMsg, setSpecifyMsg] = useState('');
  const [inputText, setInputText] = useState('');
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
  const inputRef = useRef(null);
  const specifyRef = useRef(null);
  const resultsRef = useRef(null);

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
    } catch (e) { return null; /* 冰箱載入失敗靜默 */ }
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

  // freshFridge：剛放進冰箱、state 還沒更新時，由呼叫端直接給最新的冰箱內容（按鈕點擊時傳進來的是事件，忽略）
  const [meal, setMeal] = useState(mealNow);   // 時段：早餐／午餐／晚餐／宵夜
  const handleRecommend = async (freshFridge) => {
    // 文字框有字用文字框；文字框空但冰箱有庫存 → 用冰箱庫存推薦
    const items = Array.isArray(freshFridge) ? freshFridge : fridge;
    let text = inputText.trim();
    let fromFridge = false;
    if (!text) {
      if (!items.length) {
        toast('冰箱是空的，先拍照/輸入食材或想吃的菜～');
        return;
      }
      text = `請用我冰箱裡剩下的食材推薦${mealLabel(meal)}：` + items.map(i => `${i.name}${i.amount}${i.unit}`).join('、');
      fromFridge = true;
      toast(`已使用冰箱裡的 ${items.length} 種食材推薦`);
    }
    setLoading(true);
    setRecipes([]);
    setSelectedIds({});
    setCookMode(null);
    try {
      const r = await recommend(text, { saveToFridge: !fromFridge, meal });
      setRecipes(r.matched_recipes || []);
      setSummary(r.summary || '');
      setRecMeta(r._meta || null);
      toast(`推薦了 ${(r.matched_recipes || []).length} 道菜`);
      loadFridge();
      setTimeout(() => resultsRef.current?.scrollIntoView({ behavior: 'smooth' }), 100);
    } catch (e) {
      toast('推薦失敗：' + e.message);
    } finally {
      setLoading(false);
    }
  };

  const toggleSelect = (id) => {
    setSelectedIds(prev => ({ ...prev, [id]: !prev[id] }));
  };

  const handleSpecify = async () => {
    const dish = specifyInput.trim();
    if (!dish) { toast('先告訴我你想吃什麼菜～'); return; }
    setSpecifyLoading(true);
    setRecipes([]);
    setSelectedIds({});
    setSpecifyMissing([]);
    setSpecifyMsg('');
    try {
      const r = await specify(dish);
      if (r.status === 'not_found') {
        setSpecifyMsg(r.message || `沒找到「${dish}」`);
      } else {
        setRecipes(r.matched_recipes || []);
        setSpecifyMissing(r.missing || []);
        toast(`找到 ${(r.matched_recipes || []).length} 道「${dish}」相關的菜`);
        setTimeout(() => resultsRef.current?.scrollIntoView({ behavior: 'smooth' }), 100);
      }
    } catch (e) {
      toast('查詢失敗：' + e.message);
    } finally {
      setSpecifyLoading(false);
    }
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

  // 使用者在清單上確認（可能改過名稱、數量）後才寫入冰箱
  const confirmVision = async (items) => {
    let ok = 0;
    for (const it of items) {
      if (it.name && it.name !== '未知食材') {
        try { await addFridgeItem(it); ok += 1; } catch (e) { /* 單項失敗略過 */ }
      }
    }
    setVisionOpen(false);
    setVisionItems([]);
    toast(`已放進冰箱 ${ok} 種食材`);
    // 先放進冰箱，再用冰箱裡的食材推薦
    const latest = await loadFridge();
    if (latest) handleRecommend(latest);
  };

  // 掃條碼：剛買回來的東西，放進冰箱就好（不自動推薦）
  const confirmBarcode = async (items) => {
    let ok = 0;
    for (const it of items) {
      try { await addFridgeItem(it); ok += 1; } catch (e) { /* 單項失敗略過 */ }
    }
    track('barcode_to_fridge', { count: ok });
    setBarcodeOpen(false);
    toast(`已放進冰箱 ${ok} 種食材`);
    loadFridge();
  };
  const closeBarcode = useCallback(() => setBarcodeOpen(false), []);
  const closeAdd = useCallback(() => setAddOpen(false), []);
  const openAdd = (e) => { setAddAnchor(e.currentTarget.getBoundingClientRect()); setAddOpen(true); };

  // 手動輸入：放進冰箱就好（不自動推薦）
  const confirmManual = async (items) => {
    let ok = 0;
    for (const it of items) {
      try { await addFridgeItem(it); ok += 1; } catch (e) { /* 單項失敗略過 */ }
    }
    track('manual_to_fridge', { count: ok });
    setAddOpen(false);
    toast(`已放進冰箱 ${ok} 種食材`);
    loadFridge();
  };

  const openShoppingList = async () => {
    const picked = recipes.filter(r => selectedIds[r.id]);
    if (!picked.length) { toast('先勾選至少一道菜～'); return; }
    try {
      const r = await generateShoppingList(picked);
      setShoppingList(r);
      setDrawerOpen(true);
    } catch (e) {
      toast('生成失敗：' + e.message);
    }
  };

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

  const selectedCount = Object.values(selectedIds).filter(Boolean).length;
  const isChat = mode === 'chat';
  const goto = (m) => { setMode(m); window.scrollTo({ top: 0 }); };

  return (
    <div className={`${isChat ? 'h-dvh flex flex-col' : 'min-h-dvh'} bg-slate-950 text-slate-100 relative`}>
      {/* 頂部：左上角 Logo（戴廚師帽的貓頭，點了回首頁），右邊是環境資訊與口味 */}
      <header className="sticky top-0 z-30 shrink-0 material-chrome">
        <div className="max-w-2xl mx-auto px-4 pt-[max(0.5rem,env(safe-area-inset-top))] pb-1">
          <div className="h-12 flex items-center justify-between gap-3">
            <button type="button" onClick={() => goto('home')} className="-ml-1 p-1 rounded-full text-[var(--line)] hover:bg-slate-800/70">
              <CatLogo className="size-10" />
            </button>
            <div className="flex items-center gap-2 min-w-0">
              <EnvBar />
              <button
                onClick={(e) => { setTasteAnchor(e.currentTarget.getBoundingClientRect()); setTasteOpen(true); }}
                aria-haspopup="dialog" title="我喜歡／不喜歡吃"
                className="shrink-0 h-8 px-3 rounded-full bg-slate-800/80 hover:bg-slate-700 text-xs font-semibold text-slate-200 inline-flex items-center gap-1.5"
              ><Heart className="size-3.5 text-emerald-400" strokeWidth={2} />口味</button>
            </div>
          </div>
        </div>
      </header>

      <main className={`relative max-w-2xl w-full mx-auto px-4 ${isChat ? 'flex-1 min-h-0 pt-3 pb-[calc(4.75rem+env(safe-area-inset-bottom))]' : 'pt-2 pb-36'}`}>
      {mode === 'home' ? (
        <HomePanel meal={meal} fridge={fridge} onOpenFridge={() => goto('stock')} onAddFood={openAdd} onOpenChat={() => goto('chat')} />
      ) : isChat ? (
        <ChatPanel
          onCookStart={startCook}
          onFridgeChange={loadFridge}
          onOpenShoppingList={(list) => { setShoppingList(list); setDrawerOpen(true); }}
          toast={toast}
        />
      ) : mode === 'specify' ? (
        <>
          <section className="material rounded-3xl p-5 mb-5">
            <h2 className="text-base font-semibold text-slate-100 mb-1">想吃什麼？</h2>
            <p className="text-xs text-slate-400 mb-4">對照冰箱庫存，標出還缺哪些食材</p>
            <div className="flex gap-2">
              <input
                ref={specifyRef}
                value={specifyInput}
                onChange={e => setSpecifyInput(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); handleSpecify(); } }}
                placeholder="例：番茄炒蛋、紅燒肉"
                className="flex-1 min-w-0 h-12 bg-slate-950/60 rounded-2xl px-4 text-[15px] text-slate-100 placeholder-slate-500 border border-transparent focus:outline-none focus:border-emerald-500/60"
              />
              <button
                onClick={handleSpecify}
                disabled={specifyLoading}
                className="h-12 px-5 bg-emerald-500 hover:brightness-110 disabled:opacity-50 text-on-accent font-semibold rounded-2xl whitespace-nowrap"
              >
                {specifyLoading ? '查詢中…' : '查缺補漏'}
              </button>
            </div>
          </section>

          {specifyMissing.length > 0 && (
            <div className="rise-in rounded-3xl bg-amber-500/10 p-5 mb-4">
              <p className="text-sm text-amber-300 font-semibold mb-3">還缺這些，買齊就能做</p>
              <div className="flex flex-wrap gap-2">
                {specifyMissing.map((m, i) => (
                  <span key={i} className="text-xs bg-slate-900/70 text-slate-300 px-3 py-1.5 rounded-full">
                    {m.name} {m.amount}{m.unit}
                  </span>
                ))}
              </div>
            </div>
          )}

          {specifyMsg && !specifyMissing.length && (
            <p className="mt-4 text-center text-sm text-amber-300">{specifyMsg}</p>
          )}
        </>
      ) : (
        <>
          <section className="material rounded-3xl p-5 mb-4">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-baseline gap-2">
                <h2 className="text-lg title-hand text-slate-100">我的冰箱</h2>
                <span className="text-xs text-slate-500 font-mono">{fridge.length} 種</span>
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
          </section>

          <section className="material rounded-3xl p-5 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm text-slate-400">這一餐</span>
              <MealPicker value={meal} onChange={(k) => { setMeal(k); track('meal_pick', { meal: k, from: 'stock' }); }} />
            </div>
            <textarea
              ref={inputRef}
              value={inputText}
              onChange={e => setInputText(e.target.value)}
              rows={3}
              placeholder="例：20 分鐘內搞定晚餐，不要太辣。不打字就直接用冰箱裡的食材推薦"
              className="w-full bg-slate-950/60 rounded-2xl p-4 text-[15px] leading-relaxed text-slate-100 placeholder-slate-500 border border-transparent focus:outline-none focus:border-emerald-500/60 resize-none"
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); handleRecommend(); } }}
            />
            <button
              onClick={handleRecommend}
              disabled={loading}
              className="w-full h-12 bg-emerald-500 hover:brightness-110 disabled:opacity-50 text-on-accent font-semibold rounded-2xl flex items-center justify-center gap-2"
            >
              {loading ? '正在翻食譜…' : `推薦${mealLabel(meal)}`}
            </button>
            <p className="text-center text-xs text-slate-500">
              {inputText.trim()
                ? '依照你的描述找食譜'
                : fridge.length > 0
                  ? `會用冰箱裡剩下的 ${fridge.length} 種食材配一份${mealLabel(meal)}`
                  : '輸入食材或拍照後，推薦最省事的菜'}
            </p>
          </section>
        </>
      )}

      {/* 載入中：骨架屏顯示進行中的狀態 */}
      {mode !== 'home' && !isChat && (loading || specifyLoading) && (
        <div className="mt-5 space-y-4" aria-busy="true" aria-label="載入中">
          {[0, 1, 2].map(i => (
            <div key={i} className="material rounded-3xl p-5">
              <div className="skeleton h-5 w-1/3 mb-3" />
              <div className="skeleton h-4 w-full mb-2" />
              <div className="skeleton h-4 w-2/3 mb-4" />
              <div className="flex gap-2">
                <div className="skeleton h-6 w-16" /><div className="skeleton h-6 w-20" /><div className="skeleton h-6 w-24" />
              </div>
            </div>
          ))}
        </div>
      )}

      {mode !== 'home' && !isChat && !loading && !specifyLoading && recipes.length > 0 && (
        <div ref={resultsRef} className="mt-6 rise-in">
          <p className="text-sm text-emerald-400 font-semibold mb-3">{summary}</p>
          <InsightPanel meta={recMeta} />
          <div className="grid gap-4 mt-4">
            {recipes.map(recipe => (
              <RecipeCard
                key={recipe.id}
                recipe={recipe}
                isSelected={!!selectedIds[recipe.id]}
                onToggleSelect={() => toggleSelect(recipe.id)}
                onCookStart={startCook}
              />
            ))}
          </div>
          {selectedCount >= 2 && <PrepPanel recipes={recipes.filter(r => selectedIds[r.id])} />}
          <RescueTool />
        </div>
      )}
      </main>

      {/* 底部選擇欄：選了菜才浮出來，控制放在它影響的東西旁邊 */}
      {mode !== 'home' && !isChat && selectedCount > 0 && (
        <div className="fixed z-30 bottom-[calc(5rem+env(safe-area-inset-bottom))] left-1/2 -translate-x-1/2 w-[calc(100%-2rem)] max-w-2xl">
          <div className="rise-in material-thick rounded-full pl-5 pr-1.5 py-1.5 flex items-center justify-between">
            <span className="font-semibold text-sm text-slate-100">已選 {selectedCount} 道菜</span>
            <button onClick={openShoppingList} className="h-10 px-4 bg-emerald-500 hover:brightness-110 text-on-accent rounded-full text-sm font-semibold inline-flex items-center gap-1.5">
              <ShoppingCart className="size-4" strokeWidth={2} />產生購物清單
            </button>
          </div>
        </div>
      )}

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

      <TabBar value={mode} onChange={goto} />

      <Toasts toasts={toasts} dismiss={dismissToast} />
    </div>
  );
}

// 底部分頁列（像手機 App）：首頁／對話／冰箱／點菜
const TABS = [
  { value: 'home', Icon: House, label: '首頁' },
  { value: 'chat', Icon: MessageCircle, label: '對話' },
  { value: 'stock', Icon: Refrigerator, label: '冰箱' },
  { value: 'specify', Icon: UtensilsCrossed, label: '點菜' },
];

function TabBar({ value, onChange }) {
  return (
    <nav aria-label="功能" className="fixed z-40 bottom-0 inset-x-0 bg-slate-900 border-t-[1.5px] border-[var(--line)]/15 pb-[env(safe-area-inset-bottom)]">
      <div className="max-w-2xl mx-auto grid grid-cols-4">
        {TABS.map(({ value: v, Icon, label }) => {
          const on = v === value;
          return (
            <button key={v} type="button" onClick={() => onChange(v)} aria-current={on ? 'page' : undefined}
              className={`h-16 flex flex-col items-center justify-center gap-0.5 text-xs ${on ? 'text-slate-100 font-bold' : 'text-slate-500 hover:text-slate-300'}`}>
              <Icon className="size-6" strokeWidth={on ? 2.1 : 1.6} fill={on ? 'currentColor' : 'none'} fillOpacity={on ? 0.15 : 0} />
              {label}
            </button>
          );
        })}
      </div>
    </nav>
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
            <VisionItemsEditor key={batch} items={items} onConfirm={onConfirm} confirmLabel="放進冰箱並推薦" />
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
