// 食材錄入視窗：拍照辨識／掃條碼／手動輸入（手動輸入直接在這裡填，可以一次填好幾樣、設到期日）
import { useEffect, useRef, useState } from 'react';
import { Camera, PencilLine, ScanBarcode, X } from 'lucide-react';
import { useOriginFrom, usePresence } from '../hooks';
import VisionItemsEditor from './VisionItemsEditor';

const METHODS = [
  { key: 'photo', Icon: Camera, title: '拍照辨識', en: 'Photo' },
  { key: 'barcode', Icon: ScanBarcode, title: '掃條碼', en: 'Barcode' },
  { key: 'manual', Icon: PencilLine, title: '手動輸入', en: 'By hand' },
];

export default function AddFoodDialog({ open, anchor, onClose, onPhoto, onBarcode, onManual }) {
  const [mounted, state] = usePresence(open);
  const [manual, setManual] = useState(false);
  const [batch, setBatch] = useState(0);
  const panelRef = useRef(null);
  useOriginFrom(panelRef, anchor, mounted);

  useEffect(() => {
    if (!open) return undefined;
    setManual(false);
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);
  if (!mounted) return null;

  const pick = (key, e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    if (key === 'manual') { setManual(true); setBatch(b => b + 1); return; }
    onClose();
    if (key === 'photo') onPhoto(rect);
    else onBarcode(rect);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 scrim scrim-fade" data-state={state} onClick={onClose} />
      <div ref={panelRef} role="dialog" aria-modal="true" aria-label="食材錄入" data-state={state}
        className="materialize relative w-full max-w-md material-thick bg-slate-900 rounded-3xl p-5">
        <div className="flex items-start justify-between mb-4">
          <div>
            <h3 className="text-xl title-hand text-slate-100">食材錄入</h3>
            <p className="font-hand text-lg leading-none text-slate-400">Add Food</p>
          </div>
          <button onClick={onClose} aria-label="關閉" className="w-9 h-9 -mr-1 rounded-full grid place-items-center bg-slate-800/70 hover:bg-slate-700 text-slate-300"><X className="size-4" /></button>
        </div>

        <div className="grid grid-cols-3 gap-2.5">
          {METHODS.map(({ key, Icon, title, en }) => {
            const on = manual && key === 'manual';
            return (
              <button key={key} type="button" onClick={(e) => pick(key, e)} aria-pressed={key === 'manual' ? on : undefined}
                className={`sketch flex flex-col items-center gap-1 py-4 hover:-translate-y-0.5 transition-transform ${on ? 'bg-[var(--line)] text-[#fdf3e1]' : 'bg-slate-950 text-slate-100'}`}>
                <Icon className="size-7" strokeWidth={1.6} />
                <span className="text-sm font-bold tracking-widest pl-[0.1em]">{title}</span>
                <span className={`font-hand text-sm leading-none ${on ? 'opacity-80' : 'text-slate-500'}`}>{en}</span>
              </button>
            );
          })}
        </div>

        {manual ? (
          <div className="mt-5 max-h-[50vh] overflow-y-auto scroll-edges -mx-1 px-1 py-1 rise-in">
            <VisionItemsEditor key={batch} items={[]} startBlank onConfirm={onManual} confirmLabel="放進冰箱" />
          </div>
        ) : (
          <p className="mt-4 text-xs text-slate-500 text-center">拍冰箱或一堆食材、掃包裝上的條碼，或自己打字輸入；都可以設到期日</p>
        )}
      </div>
    </div>
  );
}
