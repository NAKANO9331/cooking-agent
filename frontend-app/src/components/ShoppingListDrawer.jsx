// 购物清单抽屉组件（按前端打磨方案：右侧抽屉 + 动线分类 + 勾选划线 + 复制 Markdown）
import { useState } from 'react';

export default function ShoppingListDrawer({ isOpen, onClose, shoppingList }) {
  const [copied, setCopied] = useState(false);
  const [checkedItems, setCheckedItems] = useState({});

  if (!isOpen) return null;

  const toggleCheck = (itemName) => {
    setCheckedItems(prev => ({ ...prev, [itemName]: !prev[itemName] }));
  };

  const handleCopyMarkdown = () => {
    let md = '# 🛒 我的做饭购物清单\n\n';
    shoppingList.categories.forEach(cat => {
      md += `## ${cat.icon} ${cat.category}\n`;
      cat.items.forEach(item => {
        md += `- [ ] ${item.name} ${item.amount}${item.unit}${item.optional ? ' (可选)' : ''}\n`;
      });
      md += '\n';
    });
    navigator.clipboard.writeText(md);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/80 backdrop-blur-sm">
      <div className="drawer-panel w-full max-w-md bg-slate-900 border-l border-slate-800 h-full flex flex-col shadow-2xl">
        {/* 抽屉头部 */}
        <div className="p-5 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h2 className="text-lg font-bold text-slate-100">🛒 聚合购物清单</h2>
            <p className="text-xs text-slate-400 mt-0.5">{shoppingList.summary} · 已按菜市场动线分类</p>
          </div>
          <button onClick={onClose} className="p-2 text-slate-400 hover:text-white text-xl">✕</button>
        </div>

        {/* 动线分类清单 */}
        <div className="flex-1 overflow-y-auto p-5 space-y-6">
          {shoppingList.categories.length === 0 ? (
            <div className="text-center text-slate-500 py-10">无需购买任何食材，已有库存完全覆盖！🎉</div>
          ) : (
            shoppingList.categories.map(cat => (
              <div key={cat.category} className="space-y-2">
                <h3 className="text-xs font-bold text-emerald-400 uppercase tracking-wider">
                  {cat.icon} {cat.category}
                </h3>
                <div className="bg-slate-950/50 rounded-xl border border-slate-800/80 divide-y divide-slate-800/50">
                  {cat.items.map((item, idx) => {
                    const isChecked = !!checkedItems[item.name];
                    return (
                      <div
                        key={idx}
                        onClick={() => toggleCheck(item.name)}
                        className="flex items-center justify-between p-3 cursor-pointer hover:bg-slate-800/30 transition select-none"
                      >
                        <div className="flex items-center gap-3">
                          <input
                            type="checkbox"
                            checked={isChecked}
                            onChange={() => {}}
                            className="w-4 h-4 rounded border-slate-700 bg-slate-800 text-emerald-500 focus:ring-0"
                          />
                          <span className={`text-sm ${isChecked ? 'line-through text-slate-500' : 'text-slate-200'}`}>
                            {item.name}
                          </span>
                        </div>
                        <span className="text-xs font-mono text-slate-400">
                          {item.amount}{item.unit} {item.optional && <span className="text-slate-500">(可选)</span>}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))
          )}
        </div>

        {/* 底部一键复制栏 */}
        <div className="p-4 bg-slate-950 border-t border-slate-800">
          <button
            onClick={handleCopyMarkdown}
            className="w-full py-3 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold rounded-xl transition flex items-center justify-center gap-2"
          >
            {copied ? '✓ 已复制 Markdown 到剪贴板' : '📋 复制 Markdown 清单 (粘贴到微信)'}
          </button>
        </div>
      </div>
    </div>
  );
}
