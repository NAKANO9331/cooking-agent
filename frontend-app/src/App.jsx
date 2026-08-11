// 主界面：输入 → 推荐（骨架屏）→ 选菜 → 购物清单抽屉 + Toast
import { useCallback, useEffect, useRef, useState } from 'react';
import { clearFridge, generateShoppingList, getFridge, recommend, removeFridgeItem } from './api';
import RecipeCard from './components/RecipeCard';
import ShoppingListDrawer from './components/ShoppingListDrawer';
import FridgeChips from './components/FridgeChips';
import KnowledgePanel from './components/KnowledgePanel';

export default function App() {
  const [fridge, setFridge] = useState([]);
  const [recipes, setRecipes] = useState([]);
  const [summary, setSummary] = useState('');
  const [loading, setLoading] = useState(false);
  const [selectedIds, setSelectedIds] = useState({});
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [shoppingList, setShoppingList] = useState(null);
  const [toasts, setToasts] = useState([]);
  const [cookMode, setCookMode] = useState(null);
  const [currentStep, setCurrentStep] = useState(0);
  const inputRef = useRef(null);
  const resultsRef = useRef(null);

  const toast = useCallback((msg) => {
    const id = Date.now();
    setToasts(prev => [...prev, { id, msg }]);
    setTimeout(() => setToasts(prev => prev.filter(t => t.id !== id)), 2200);
  }, []);

  const loadFridge = useCallback(async () => {
    try {
      const r = await getFridge();
      setFridge(r.items || []);
    } catch (e) { /* 冰箱加载失败静默 */ }
  }, []);

  useEffect(() => { loadFridge(); }, [loadFridge]);

  const handleRecommend = async () => {
    const text = inputRef.current?.value.trim();
    if (!text) { toast('先描述一下冰箱里有什么～'); return; }
    setLoading(true);
    setRecipes([]);
    setSelectedIds({});
    setCookMode(null);
    try {
      const r = await recommend(text);
      setRecipes(r.matched_recipes || []);
      setSummary(r.summary || '');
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

  const startCook = (recipe) => {
    setCookMode(recipe);
    setCurrentStep(0);
  };

  // 做菜专注模式：超大字号 + 分步 + 查刀工知识
  if (cookMode) {
    const step = cookMode.steps[currentStep];
    return (
      <div className="min-h-screen bg-ink-950 flex flex-col">
        <div className="flex items-center justify-between p-4 border-b border-slate-800">
          <button onClick={() => setCookMode(null)} className="text-slate-400 hover:text-white text-sm">← 返回</button>
          <h1 className="text-lg font-bold text-slate-100">{cookMode.title}</h1>
          <span className="text-xs text-slate-500">{currentStep + 1}/{cookMode.steps.length}</span>
        </div>
        <div className="flex-1 flex flex-col items-center justify-center p-8 gap-8">
          <div className="text-center">
            <div className="text-5xl font-black text-emerald-400 mb-3">{step.title}</div>
            <p className="text-3xl text-slate-100 leading-relaxed max-w-2xl">{step.instruction}</p>
            {step.tip && <p className="mt-4 text-xl text-amber-300/80">💡 {step.tip}</p>}
            {step.timer_seconds > 0 && (
              <div className="mt-6 text-2xl text-slate-400">⏲ {step.timer_seconds} 秒</div>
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
              onClick={() => currentStep >= cookMode.steps.length - 1
                ? (setCookMode(null), toast('🎉 做完啦，开吃！'))
                : setCurrentStep(currentStep + 1)}
              className="px-8 py-4 bg-emerald-500 hover:bg-emerald-400 text-slate-950 text-xl font-bold rounded-2xl"
            >
              {currentStep >= cookMode.steps.length - 1 ? '完成 🎉' : '下一步 →'}
            </button>
          </div>
        </div>
      </div>
    );
  }

  const selectedCount = Object.values(selectedIds).filter(Boolean).length;

  return (
    <div className="min-h-screen max-w-3xl mx-auto px-4 py-8">
      {/* 顶部 */}
      <header className="text-center mb-8">
        <h1 className="text-3xl font-black text-slate-100 tracking-tight">
          🍳 <span className="text-emerald-400">冰箱消库存</span> · 智能烹饪管家
        </h1>
        <p className="text-sm text-slate-500 mt-2">告诉我冰箱里有什么，帮你决定今晚吃什么</p>
      </header>

      {/* 冰箱库存 */}
      <section className="bg-slate-900/60 border border-slate-800 rounded-2xl p-5 mb-5">
        <h2 className="text-sm font-bold text-slate-300 mb-3">🧊 我的冰箱</h2>
        <FridgeChips
          items={fridge}
          onRemove={async (name) => { await removeFridgeItem(name); loadFridge(); toast(`已移除 ${name}`); }}
          onClear={async () => { if (confirm('确定清空冰箱？')) { await clearFridge(); loadFridge(); toast('冰箱已清空'); } }}
        />
      </section>

      {/* 输入区 */}
      <section className="bg-slate-900/60 border border-slate-800 rounded-2xl p-5">
        <textarea
          ref={inputRef}
          rows={3}
          placeholder="例：冰箱里有2个西红柿、3个鸡蛋、半块豆腐。调料有盐生抽油蒜。只有平底锅和电饭煲，想在20分钟内搞定晚餐，不要太辣。"
          className="w-full bg-slate-950/60 border border-slate-800 rounded-xl p-3 text-sm text-slate-200 placeholder-slate-600 focus:outline-none focus:border-emerald-500/50 resize-none"
          onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleRecommend(); } }}
        />
        <button
          onClick={handleRecommend}
          disabled={loading}
          className="mt-3 w-full py-3 bg-emerald-500 hover:bg-emerald-400 disabled:opacity-50 text-slate-950 font-bold rounded-xl transition"
        >
          {loading ? '⏳ 正在翻菜谱库…' : '🍳 推荐菜谱'}
        </button>
      </section>

      {/* 骨架屏 */}
      {loading && (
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
      {!loading && recipes.length > 0 && (
        <div ref={resultsRef} className="mt-5">
          <p className="text-sm text-emerald-400 font-semibold mb-3">{summary}</p>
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
        </div>
      )}

      {!loading && recipes.length === 0 && (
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

      {/* Toast */}
      <div className="fixed top-4 right-4 z-[60] space-y-2">
        {toasts.map(t => (
          <div key={t.id} className="toast-item bg-slate-800 border border-slate-700 text-slate-200 text-sm px-4 py-2.5 rounded-xl shadow-lg">
            {t.msg}
          </div>
        ))}
      </div>
    </div>
  );
}
