// 主界面：输入 → 推荐（骨架屏）→ 选菜 → 购物清单抽屉 + Toast
import { useCallback, useEffect, useRef, useState } from 'react';
import { clearFridge, consume, generateShoppingList, getFridge, recommend, removeFridgeItem, specify, undo } from './api';
import RecipeCard from './components/RecipeCard';
import ShoppingListDrawer from './components/ShoppingListDrawer';
import FridgeChips from './components/FridgeChips';
import KnowledgePanel from './components/KnowledgePanel';
import PrepPanel from './components/PrepPanel';
import CostPanel from './components/CostPanel';
import RescueTool from './components/RescueTool';
import StepTimer from './components/StepTimer';
import EnvBar from './components/EnvBar';
import InsightPanel from './components/InsightPanel';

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
  const [mode, setMode] = useState('stock');      // 'stock' 消库存 | 'specify' 指定点菜
  const [specifyInput, setSpecifyInput] = useState('');
  const [specifyLoading, setSpecifyLoading] = useState(false);
  const [specifyMissing, setSpecifyMissing] = useState([]);
  const [specifyMsg, setSpecifyMsg] = useState('');
  const [inputText, setInputText] = useState('');
  const [visionOpen, setVisionOpen] = useState(false);
  const [visionItems, setVisionItems] = useState([]);
  const [visionLoading, setVisionLoading] = useState(false);
  const [visionMsg, setVisionMsg] = useState('');
  const fileRef = useRef(null);
  const inputRef = useRef(null);
  const specifyRef = useRef(null);
  const resultsRef = useRef(null);

  const toast = useCallback((msg, action) => {
    const id = Date.now();
    setToasts(prev => [...prev, { id, msg, action }]);
    setTimeout(() => setToasts(prev => prev.filter(t => t.id !== id)), action ? 8000 : 2200);
  }, []);

  const loadFridge = useCallback(async () => {
    try {
      const r = await getFridge();
      setFridge(r.items || []);
    } catch (e) { /* 冰箱加载失败静默 */ }
  }, []);

  useEffect(() => { loadFridge(); }, [loadFridge]);

  const handleRecommend = async () => {
    // 逻辑优化：文本框有字用文本框；文本框空但冰箱有库存 → 自动用冰箱库存推荐
    let text = inputText.trim();
    if (!text) {
      if (!fridge.length) {
        toast('冰箱是空的，先拍照/输入食材或想吃的菜～');
        return;
      }
      text = '请用我冰箱里的现有食材推荐菜谱：' + fridge.map(i => `${i.name}${i.amount}${i.unit}`).join('、');
      toast(`📦 已自动使用冰箱 ${fridge.length} 种库存推荐`);
    }
    setLoading(true);
    setRecipes([]);
    setSelectedIds({});
    setCookMode(null);
    try {
      const r = await recommend(text);
      setRecipes(r.matched_recipes || []);
      setSummary(r.summary || '');
      setRecMeta(r._meta || null);
      toast(`推荐了 ${(r.matched_recipes || []).length} 道菜 🍳`);
      loadFridge();
      setTimeout(() => resultsRef.current?.scrollIntoView({ behavior: 'smooth' }), 100);
    } catch (e) {
      toast('推荐失败：' + e.message);
    } finally {
      setLoading(false);
    }
  };

  const toggleSelect = (id) => {
    setSelectedIds(prev => ({ ...prev, [id]: !prev[id] }));
  };

  const handleSpecify = async () => {
    const dish = specifyInput.trim();
    if (!dish) { toast('先告诉我你想吃什么菜～'); return; }
    setSpecifyLoading(true);
    setRecipes([]);
    setSelectedIds({});
    setSpecifyMissing([]);
    setSpecifyMsg('');
    try {
      const r = await specify(dish);
      if (r.status === 'not_found') {
        setSpecifyMsg(r.message || `没找到「${dish}」`);
      } else {
        setRecipes(r.matched_recipes || []);
        setSpecifyMissing(r.missing || []);
        toast(`找到 ${(r.matched_recipes || []).length} 道「${dish}」相关菜 🎯`);
        setTimeout(() => resultsRef.current?.scrollIntoView({ behavior: 'smooth' }), 100);
      }
    } catch (e) {
      toast('查询失败：' + e.message);
    } finally {
      setSpecifyLoading(false);
    }
  };

  const handleVisionFile = async (file) => {
    if (!file) return;
    // 压缩到合理尺寸再上传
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
      setVisionMsg(r.message || '');
    } catch (e) {
      setVisionMsg('识别失败：' + e.message);
    } finally {
      setVisionLoading(false);
    }
  };

  const confirmVision = async () => {
    // 把识别到的食材写入冰箱
    for (const it of visionItems) {
      if (it.name && it.name !== '未知食材') {
        try { await api('/api/fridge/items', { name: it.name, amount: it.amount, unit: it.unit }); } catch (e) { /* 忽略 */ }
      }
    }
    setVisionOpen(false);
    setVisionItems([]);
    loadFridge();
    toast(`已入库 ${visionItems.length} 种食材 🧊`);
  };

  const openShoppingList = async () => {
    const picked = recipes.filter(r => selectedIds[r.id]);
    if (!picked.length) { toast('先勾选至少一道菜～'); return; }
    try {
      const r = await generateShoppingList(picked);
      setShoppingList(r);
      setDrawerOpen(true);
    } catch (e) {
      toast('生成失败：' + e.message);
    }
  };

  const handleFinishCook = async () => {
    const recipe = cookMode;
    // HITL：确认扣减库存
    const spent = (recipe.ingredients_used || []).filter(i => i.is_existing).length;
    if (!confirm(`🎉 做完「${recipe.title}」了吗？\n\n确认后将从冰箱扣减 ${spent} 种已有食材的用量（可撤销）。`)) return;
    try {
      const r = await consume(recipe.id);
      loadFridge();
      setCookMode(null);
      const spentCount = (r.consumed?.length || 0) + (r.removed?.length || 0);
      toast(`🎉 做完啦！已扣减库存（${spentCount} 种食材）`, {
        label: '↩️ 撤销',
        onClick: async () => {
          const u = await undo();
          loadFridge();
          toast(u.message || '已撤销');
        },
      });
    } catch (e) {
      toast('扣减失败：' + e.message);
    }
  };

  const startCook = (recipe) => {
    setCookMode(recipe);
    setCurrentStep(0);
  };

  // 做菜专注模式：超大字号 + 分步 + 查刀工知识
  if (cookMode) {
    const steps = cookMode.steps || [];
    const step = steps[currentStep];
    const isLastStep = currentStep >= steps.length - 1;
    // 备菜/烹饪阶段区分：步骤文本含处理/洗/切/腌/泡 → 备菜阶段
    const PREP_KW = ['处理', '剥', '去虾线', '洗', '切', '腌', '泡', '剁', '拍', '打蛋', '焯'];
    const isPrepPhase = step && PREP_KW.some(k => (step.instruction || '').includes(k));
    const handleNextStep = () => {
      if (!isLastStep) {
        // 没到最后一步：正常翻页，绝不弹窗
        setCurrentStep(currentStep + 1);
      } else {
        // 真正到最后一步才触发 HITL 确认
        handleFinishCook();
      }
    };
    return (
      <div className="min-h-screen bg-ink-950 flex flex-col">
        <div className="flex items-center justify-between p-4 border-b border-slate-800">
          <button onClick={() => setCookMode(null)} className="text-slate-400 hover:text-white text-sm">← 返回</button>
          <h1 className="text-lg font-bold text-slate-100">{cookMode.title}</h1>
          <span className="text-xs text-slate-500">{currentStep + 1}/{steps.length}</span>
        </div>
        <div className="flex-1 flex flex-col items-center justify-center p-8 gap-8">
          <div className="text-center">
            {isPrepPhase && (
              <div className="mb-2 inline-block text-xs font-bold px-2.5 py-1 rounded-full bg-sky-500/10 text-sky-400 border border-sky-500/30">🧺 备菜阶段</div>
            )}
            <div className="text-5xl font-black text-emerald-400 mb-3">{step.title}</div>
            <p className="text-3xl text-slate-100 leading-relaxed max-w-2xl">{step.instruction}</p>
            {step.tip && <p className="mt-4 text-xl text-amber-300/80">💡 {step.tip}</p>}
            {step.timer_seconds > 0 && (
              <StepTimer initialSeconds={step.timer_seconds} />
            )}
          </div>
          {/* 查刀工/预处理：按当前菜的食材搜知识库 */}
          <KnowledgePanel recipe={cookMode} />
          <div className="flex gap-4">
            <button
              onClick={() => setCurrentStep(Math.max(0, currentStep - 1))}
              disabled={currentStep === 0}
              className="px-8 py-4 bg-slate-800 disabled:opacity-30 text-slate-200 text-xl font-bold rounded-2xl"
            >上一步</button>
            <button
              onClick={handleNextStep}
              className="px-8 py-4 bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xl font-bold rounded-2xl"
            >
              {isLastStep ? '完成 🎉' : '下一步 →'}
            </button>
          </div>
        </div>
      </div>
    );
  }

  const selectedCount = Object.values(selectedIds).filter(Boolean).length;

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 relative overflow-hidden">
      {/* 背景渐变漫反射光源（美化1.0）*/}
      <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[700px] h-[350px] bg-emerald-500/10 blur-[140px] rounded-full pointer-events-none" />
      <div className="absolute top-1/3 left-1/2 -translate-x-1/2 w-[500px] h-[250px] bg-teal-500/5 blur-[120px] rounded-full pointer-events-none" />
      <div className="min-h-screen max-w-2xl mx-auto px-4 py-8 relative z-10">
      {/* 顶部 */}
      <header className="text-center mb-6">
        <h1 className="text-3xl font-black text-slate-100 tracking-tight">
          🍳 <span className="text-emerald-400">智能烹饪管家</span>
        </h1>
        <p className="text-sm text-slate-500 mt-2">消库存推荐 · 指定点菜 · 买菜不浪费</p>
      </header>

      {/* 前台环境信息栏：时间/位置/天气 */}
      <EnvBar />

      {/* 模式切换 Tab */}
      <div className="flex space-x-3 border-b border-slate-800 pb-3 mb-5">
        <button
          onClick={() => setMode('stock')}
          className={`px-4 py-2 text-sm font-bold rounded-t-xl transition ${mode === 'stock'
            ? 'border-b-2 border-emerald-500 text-emerald-400 bg-emerald-500/10'
            : 'text-slate-400 hover:text-slate-200'}`}
        >🧊 冰箱消库存</button>
        <button
          onClick={() => setMode('specify')}
          className={`px-4 py-2 text-sm font-bold rounded-t-xl transition ${mode === 'specify'
            ? 'border-b-2 border-emerald-500 text-emerald-400 bg-emerald-500/10'
            : 'text-slate-400 hover:text-slate-200'}`}
        >🎯 指定点菜</button>
      </div>

      {/* 指定点菜模式 */}
      {mode === 'specify' ? (
        <>
          <section className="bg-slate-900/60 border border-slate-800 rounded-2xl p-5 mb-5">
            <h2 className="text-sm font-bold text-slate-300 mb-3">🎯 想吃什么？查缺补漏</h2>
            <div className="flex gap-2">
              <input
                ref={specifyRef}
                value={specifyInput}
                onChange={e => setSpecifyInput(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); handleSpecify(); } }}
                placeholder="例：番茄炒蛋 / 红烧肉 / 鱼香肉丝"
                className="flex-1 bg-slate-950/60 border border-slate-800 rounded-xl px-3 py-3 text-sm text-slate-200 placeholder-slate-600 focus:outline-none focus:border-emerald-500/50"
              />
              <button
                onClick={handleSpecify}
                disabled={specifyLoading}
                className="px-5 py-3 bg-emerald-500 hover:bg-emerald-400 disabled:opacity-50 text-slate-950 font-bold rounded-xl transition"
              >
                {specifyLoading ? '⏳' : '查缺补漏'}
              </button>
            </div>
            <p className="text-xs text-slate-600 mt-2">自动对照冰箱库存，标出还缺哪些食材，一键补齐</p>
          </section>

          {/* 缺失汇总 */}
          {specifyMissing.length > 0 && (
            <div className="bg-amber-500/10 border border-amber-500/30 rounded-2xl p-4 mb-4">
              <p className="text-sm text-amber-300 font-semibold mb-2">🛒 还缺这些，买齐就能做：</p>
              <div className="flex flex-wrap gap-2">
                {specifyMissing.map((m, i) => (
                  <span key={i} className="text-xs bg-slate-900/70 text-slate-300 px-2.5 py-1 rounded-lg border border-slate-700">
                    {m.name} {m.amount}{m.unit}
                  </span>
                ))}
              </div>
            </div>
          )}

          {specifyMsg && !specifyMissing.length && (
            <p className="mt-4 text-center text-sm text-amber-300/80">{specifyMsg}</p>
          )}
        </>
      ) : (
        <>
          {/* 冰箱库存（美化1.0：玻璃拟态 + 发光边框）*/}
          <section className="bg-slate-900/70 backdrop-blur-xl border border-slate-800 rounded-2xl p-5 mb-5 shadow-2xl transition-all hover:border-slate-700/80">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <span className="text-lg">🧊</span>
                <h2 className="text-sm font-bold text-slate-200">我的冰箱库存</h2>
                <span className="text-[11px] px-2 py-0.5 rounded-full bg-slate-800 text-slate-400 font-mono">{fridge.length} 种食材</span>
              </div>
              <button
                onClick={() => setVisionOpen(true)}
                className="px-3 py-1.5 bg-slate-800/80 hover:bg-slate-700 text-xs text-slate-300 rounded-xl border border-slate-700/60 transition flex items-center gap-1 shadow-sm"
              >📷 拍照识食材</button>
            </div>
            <FridgeChips
              items={fridge}
              onRemove={async (name) => { await removeFridgeItem(name); loadFridge(); toast(`已移除 ${name}`); }}
              onClear={async () => { if (confirm('确定清空冰箱？')) { await clearFridge(); loadFridge(); toast('冰箱已清空'); } }}
            />
          </section>

          {/* 输入与推荐主卡片（美化1.0：玻璃拟态 + 渐变发光按钮）*/}
          <section className="bg-slate-900/70 backdrop-blur-xl border border-slate-800 rounded-2xl p-5 shadow-2xl space-y-4">
            <textarea
              ref={inputRef}
              value={inputText}
              onChange={e => setInputText(e.target.value)}
              rows={3}
              placeholder="例：想在20分钟内搞定晚餐，不要太辣。若不打字，点击按钮将直接分析冰箱所有食材～"
              className="w-full bg-slate-950/90 border border-slate-800/90 rounded-xl p-3.5 text-sm text-slate-200 placeholder-slate-600 focus:outline-none focus:border-emerald-500 focus:ring-1 focus:ring-emerald-500/50 transition resize-none shadow-inner"
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleRecommend(); } }}
            />
            <button
              onClick={handleRecommend}
              disabled={loading}
              className="w-full py-3.5 bg-gradient-to-r from-emerald-500 to-teal-500 hover:from-emerald-400 hover:to-teal-400 active:scale-[0.99] disabled:opacity-50 text-slate-950 font-black rounded-xl transition shadow-lg shadow-emerald-500/20 flex items-center justify-center gap-2 text-sm"
            >
              <span>🔍</span>
              <span>{loading ? '正在翻菜谱库…' : '一键智能生成推荐菜谱'}</span>
            </button>
            <p className="text-center text-[11px] text-slate-500">
              💡 {inputText.trim()
                ? '按当前输入与需求匹配菜谱'
                : fridge.length > 0
                  ? `已自动结合冰箱 ${fridge.length} 种食材量化规则匹配`
                  : '输入食材或拍照后，为你推荐最省心的菜'}
            </p>
          </section>
        </>
      )}

      {/* 骨架屏 */}
      {(loading || specifyLoading) && (
        <div className="mt-5 space-y-4">
          {[0, 1, 2].map(i => (
            <div key={i} className="bg-slate-900/60 border border-slate-800 rounded-2xl p-5">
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

      {/* 推荐结果 */}
      {!loading && !specifyLoading && recipes.length > 0 && (
        <div ref={resultsRef} className="mt-5">
          <p className="text-sm text-emerald-400 font-semibold mb-3">{summary}</p>
          {/* 智能提示：临期/反思/口感/季节 */}
          <InsightPanel meta={recMeta} />
          <div className="grid gap-4">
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
          {/* 备菜流水线（勾选 2 道以上出现）*/}
          {selectedCount >= 2 && <PrepPanel recipes={recipes.filter(r => selectedIds[r.id])} />}
          {/* 伙食账本（勾选 ≥1 道出现）*/}
          {selectedCount >= 1 && <CostPanel recipes={recipes.filter(r => selectedIds[r.id])} />}
          {/* 翻车救场（常驻）*/}
          <RescueTool />
        </div>
      )}

      {!loading && !specifyLoading && recipes.length === 0 && mode === 'stock' && (
        <p className="mt-5 text-center text-sm text-slate-600">输入食材后，为你推荐最省心的菜</p>
      )}

      {/* 底部选择栏 */}
      {selectedCount > 0 && (
        <div className="fixed bottom-4 left-1/2 -translate-x-1/2 w-[calc(100%-2rem)] max-w-3xl bg-emerald-600 text-slate-950 rounded-2xl px-5 py-3 shadow-2xl flex items-center justify-between">
          <span className="font-bold text-sm">已选 {selectedCount} 道菜</span>
          <button onClick={openShoppingList} className="bg-slate-950 text-emerald-400 hover:bg-slate-800 px-4 py-2 rounded-xl text-sm font-bold transition">
            🛒 生成购物清单
          </button>
        </div>
      )}

      {/* 购物清单抽屉 */}
      {shoppingList && (
        <ShoppingListDrawer
          isOpen={drawerOpen}
          onClose={() => setDrawerOpen(false)}
          shoppingList={shoppingList}
        />
      )}

      {/* 拍照识别弹窗 */}
      {visionOpen && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4" onClick={() => setVisionOpen(false)}>
          <div className="bg-slate-900 border border-slate-700 rounded-2xl p-5 w-full max-w-md" onClick={e => e.stopPropagation()}>
            <h3 className="text-lg font-bold text-slate-100 mb-3">📷 拍照/上传识别食材</h3>
            <input
              ref={fileRef}
              type="file"
              accept="image/*"
              capture="environment"
              className="hidden"
              onChange={e => { const f = e.target.files?.[0]; if (f) handleVisionFile(f); e.target.value = ''; }}
            />
            <button
              onClick={() => fileRef.current?.click()}
              disabled={visionLoading}
              className="w-full py-3 bg-emerald-500 hover:bg-emerald-400 disabled:opacity-50 text-slate-950 font-bold rounded-xl transition"
            >
              {visionLoading ? '⏳ 识别中…' : '选择照片 / 拍摄'}
            </button>
            <p className="text-xs text-slate-500 mt-2">拍冰箱内部或一堆食材，自动识别种类和数量</p>
            {visionMsg && <p className="text-xs text-slate-400 mt-2">{visionMsg}</p>}
            {visionItems.length > 0 && (
              <div className="mt-3 space-y-2 max-h-60 overflow-y-auto">
                {visionItems.map((it, i) => (
                  <div key={i} className="flex items-center gap-2 bg-slate-950/50 border border-slate-800 rounded-xl px-3 py-2">
                    <span className="flex-1 text-sm text-slate-200">{it.name}</span>
                    <input
                      value={it.amount}
                      onChange={e => { const arr = [...visionItems]; arr[i] = { ...it, amount: e.target.value }; setVisionItems(arr); }}
                      className="w-16 bg-slate-800 border border-slate-700 rounded-lg px-2 py-1 text-sm text-slate-200 text-center"
                    />
                    <input
                      value={it.unit}
                      onChange={e => { const arr = [...visionItems]; arr[i] = { ...it, unit: e.target.value }; setVisionItems(arr); }}
                      className="w-12 bg-slate-800 border border-slate-700 rounded-lg px-2 py-1 text-sm text-slate-200 text-center"
                    />
                    <button onClick={() => setVisionItems(arr => arr.filter((_, j) => j !== i))} className="text-slate-500 hover:text-red-400">✕</button>
                  </div>
                ))}
              </div>
            )}
            {visionItems.length > 0 && (
              <div className="flex gap-2 mt-4">
                <button onClick={() => setVisionOpen(false)} className="flex-1 py-2.5 bg-slate-800 hover:bg-slate-700 text-slate-300 font-bold rounded-xl text-sm">取消</button>
                <button onClick={confirmVision} className="flex-1 py-2.5 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold rounded-xl text-sm">✅ 确认入库</button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Toast */}
      <div className="fixed top-4 right-4 z-[60] space-y-2">
        {toasts.map(t => (
          <div key={t.id} className="toast-item bg-slate-800 border border-slate-700 text-slate-200 text-sm px-4 py-2.5 rounded-xl shadow-lg flex items-center gap-3">
            <span>{t.msg}</span>
            {t.action && (
              <button
                onClick={() => { t.action.onClick(); setToasts(prev => prev.filter(x => x.id !== t.id)); }}
                className="px-2.5 py-1 bg-emerald-600 text-slate-950 text-xs font-bold rounded-lg hover:bg-emerald-500 whitespace-nowrap"
              >{t.action.label}</button>
            )}
          </div>
        ))}
      </div>
      </div>
    </div>
  );
}
