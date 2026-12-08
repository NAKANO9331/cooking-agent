// 照片辨識結果：一行一項的可編輯清單（對話卡片與「拍照辨識」視窗共用）
// - 同名同單位的物品合併成一行、數量相加（兩根香蕉 → 香蕉 ×2）
// - 「物品」「數量」「到期日」都能直接改；可以刪掉辨識錯的、補上漏掉的
// - 到期日先帶入辨識時預估的保存天數（包裝上有期限就照期限），清空 = 依食材種類估算
// - 按確認時再合併一次（例如把「西紅柿」改成「番茄」後，和原本的番茄併成一行）
// - 掃條碼：清單開著時 items 會一筆筆增加，只把新來的接在後面（不會蓋掉已經改過的內容）；
//   同一個條碼再掃一次 → 那一行加一包。查不到的條碼名稱留空，要填好（或刪掉）才能放進冰箱
import { useEffect, useMemo, useRef, useState } from 'react';
import { CalendarClock, Check, Plus, X } from 'lucide-react';
import { dateToDays, daysToDate, mergeItems, todayISO } from '../visionItems';

let seq = 0;
const nextId = () => `v${++seq}`;

const validAmount = (a) => /^\d+(\.\d+)?$/.test(String(a).trim()) && Number(a) > 0;
const validExpire = (e) => !e || (dateToDays(e) ?? -1) >= 0;   // 沒填可以；填了不能是過去的日期
const toRow = ({ shelf_days: days, ...it }) => ({ ...it, expire: daysToDate(days), id: nextId() });

// 新掃到的一項：同一個條碼已經在清單上 → 那一行數量加一包；否則接在最後
function appendScanned(rows, it) {
  const code = it.codes?.[0];
  const hit = code && rows.find(r => r.codes?.includes(code));
  if (!hit) return [...rows, toRow(it)];
  const sum = Number(hit.amount) + Number(it.amount);
  return rows.map(r => (r === hit ? {
    ...r,
    amount: validAmount(r.amount) && Number.isFinite(sum) ? String(Math.round(sum * 100) / 100) : r.amount,
    codes: [...r.codes, ...it.codes],
  } : r));
}

function expireHint(expire) {
  if (!expire) return { text: '依食材種類估算', urgent: false };
  const d = dateToDays(expire);
  if (d === null || d < 0) return { text: '日期已過', urgent: true };
  return { text: d === 0 ? '今天到期' : `還有 ${d} 天`, urgent: d <= 3 };
}

const fieldCls = 'min-w-0 bg-slate-950/60 rounded-xl px-2.5 text-slate-100 placeholder-slate-500 border focus:outline-none focus:border-emerald-500/60 disabled:opacity-60';
const inputCls = `h-9 text-sm ${fieldCls}`;
const dateCls = `h-8 text-xs ${fieldCls}`;

export default function VisionItemsEditor({ items, onConfirm, confirmLabel = '放進冰箱', startBlank = false }) {
  const initial = useMemo(() => {
    const list = items || [];
    const unnamedScans = list.filter(it => !(it.name || '').trim() && it.codes?.length);   // mergeItems 會丟掉沒名稱的
    const rows = [...mergeItems(list), ...unnamedScans].map(toRow);
    // 手動輸入：一開始就給一行空白讓人直接填
    return rows.length || !startBlank ? rows : [{ id: nextId(), name: '', amount: '1', unit: '個', expire: '' }];
  }, [items, startBlank]);
  const [rows, setRows] = useState(initial);
  const seen = useRef((items || []).length);
  useEffect(() => {
    const list = items || [];
    if (list.length <= seen.current) return;
    const incoming = list.slice(seen.current);
    seen.current = list.length;
    setRows(rs => incoming.reduce(appendScanned, rs));
  }, [items]);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [tried, setTried] = useState(false);
  const listRef = useRef(null);

  const update = (id, patch) => setRows(rs => rs.map(r => (r.id === id ? { ...r, ...patch } : r)));
  const remove = (id) => setRows(rs => rs.filter(r => r.id !== id));
  const add = () => {
    setRows(rs => [...rs, { id: nextId(), name: '', amount: '1', unit: '個', expire: '' }]);
    // 新的一行出現後直接把游標放進「物品」欄
    requestAnimationFrame(() => listRef.current?.querySelector('li:last-child input')?.focus());
  };

  const filled = rows.filter(r => r.name.trim());
  const invalid = filled.filter(r => !validAmount(r.amount));
  const badExpire = filled.filter(r => !validExpire(r.expire));
  const unnamed = rows.filter(r => !r.name.trim() && r.codes?.length);   // 查不到、還沒填名稱的條碼
  const confirm = async () => {
    setTried(true);
    if (!filled.length || invalid.length || badExpire.length || unnamed.length) return;
    setSaving(true);
    try {
      const merged = mergeItems(filled);
      await onConfirm(merged.map(({ id: _id, expire, ...it }) => (
        expire ? { ...it, shelf_days: dateToDays(expire) } : it)));
      setRows(merged);          // 存好後顯示合併後的樣子，和「已放進冰箱（N 項）」一致
      setSaved(true);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      {/* 表頭和每一行用同樣的排版，欄位才會對齊 */}
      <div className="flex items-center gap-2 pb-1.5 text-[11px] text-slate-500" aria-hidden="true">
        <span className="flex-1 pl-2.5">物品</span>
        <span className="invisible text-sm">×</span>
        <span className="w-16 text-center">數量</span>
        <span className="w-14 text-center">單位</span>
        {!saved && <span className="w-8 -mr-1" />}
      </div>
      <ul ref={listRef} className="space-y-3">
        {rows.map((r, i) => {
          const bad = tried && r.name.trim() && !validAmount(r.amount);
          const badDate = tried && r.name.trim() && !validExpire(r.expire);
          const needName = !r.name.trim() && r.codes?.length;
          const hint = expireHint(r.expire);
          const label = r.name || `第 ${i + 1} 項`;
          return (
            <li key={r.id} className="space-y-1.5">
              <div className="flex items-center gap-2">
                <input
                  value={r.name}
                  onChange={e => update(r.id, { name: e.target.value })}
                  disabled={saved}
                  placeholder="物品名稱"
                  aria-label={`第 ${i + 1} 項物品`}
                  aria-invalid={(tried && needName) || undefined}
                  className={`${inputCls} flex-1 ${tried && needName ? 'border-red-500/70' : 'border-slate-700/60'}`}
                />
                <span className="text-slate-500 text-sm" aria-hidden="true">×</span>
                <input
                  value={r.amount}
                  onChange={e => update(r.id, { amount: e.target.value })}
                  disabled={saved}
                  inputMode="decimal"
                  aria-label={`${r.name || `第 ${i + 1} 項`}數量`}
                  aria-invalid={bad || undefined}
                  className={`${inputCls} w-16 text-center tabular-nums ${bad ? 'border-red-500/70' : 'border-slate-700/60'}`}
                />
                <input
                  value={r.unit}
                  onChange={e => update(r.id, { unit: e.target.value })}
                  disabled={saved}
                  aria-label={`${r.name || `第 ${i + 1} 項`}單位`}
                  placeholder="單位"
                  className={`${inputCls} w-14 text-center border-slate-700/60`}
                />
                {!saved && (
                  <button onClick={() => remove(r.id)} aria-label={`刪除${r.name || `第 ${i + 1} 項`}`}
                    className="shrink-0 w-8 h-8 -mr-1 rounded-full grid place-items-center text-slate-500 hover:text-red-400 hover:bg-slate-800/70">
                    <X className="size-4" />
                  </button>
                )}
              </div>
              {r.note && (
                <p className={`pl-2.5 text-[11px] leading-4 ${needName ? 'text-amber-300' : 'text-slate-500'}`}>{r.note}</p>
              )}
              <div className="flex items-center gap-2 pl-2.5 text-xs">
                <CalendarClock className="size-3.5 shrink-0 text-slate-500" strokeWidth={1.75} aria-hidden="true" />
                <span className="text-slate-500 whitespace-nowrap" aria-hidden="true">到期</span>
                <input
                  type="date"
                  value={r.expire}
                  min={todayISO()}
                  onChange={e => update(r.id, { expire: e.target.value })}
                  disabled={saved}
                  aria-label={`${label}到期日`}
                  aria-invalid={badDate || undefined}
                  className={`${dateCls} w-[9.5rem] tabular-nums ${badDate ? 'border-red-500/70' : 'border-slate-700/60'}`}
                />
                <span className={`truncate ${hint.urgent ? 'text-amber-300' : 'text-slate-500'}`}>{hint.text}</span>
              </div>
            </li>
          );
        })}
      </ul>

      {tried && invalid.length > 0 && (
        <p role="alert" className="mt-2 text-xs text-red-400">數量要填大於 0 的數字（例如 2 或 0.5）</p>
      )}
      {tried && badExpire.length > 0 && (
        <p role="alert" className="mt-2 text-xs text-red-400">到期日不能早於今天；不確定可以清空，會依食材種類估算</p>
      )}
      {tried && unnamed.length > 0 && (
        <p role="alert" className="mt-2 text-xs text-red-400">有 {unnamed.length} 個條碼查不到，填上名稱（或刪掉）才能放進冰箱</p>
      )}
      {tried && !filled.length && !unnamed.length && (
        <p role="alert" className="mt-2 text-xs text-red-400">清單是空的，至少留一項</p>
      )}

      <div className="mt-3 flex items-center justify-between gap-2">
        {!saved ? (
          <button onClick={add} className="h-8 px-3 -ml-1 rounded-full text-xs text-slate-400 hover:text-slate-100 hover:bg-slate-800/70 inline-flex items-center gap-1">
            <Plus className="size-3.5" strokeWidth={2} />新增一項
          </button>
        ) : <span />}
        {saved ? (
          <span className="h-9 inline-flex items-center gap-1.5 text-sm font-semibold text-emerald-400" role="status">
            <Check className="size-4" strokeWidth={2.25} />已放進冰箱（{mergeItems(filled).length} 項）
          </span>
        ) : (
          <button onClick={confirm} disabled={saving}
            className="h-9 px-4 rounded-full bg-emerald-500 hover:brightness-110 disabled:opacity-50 text-on-accent text-sm font-semibold inline-flex items-center gap-1.5">
            <Check className="size-4" strokeWidth={2.25} />{saving ? '處理中…' : `${confirmLabel}（${mergeItems(filled).length} 項）`}
          </button>
        )}
      </div>
    </div>
  );
}
