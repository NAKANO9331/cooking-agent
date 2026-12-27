// 掃條碼進冰箱：相機連續掃（一次掃好幾樣）→ 查商品 → 可修改的清單 → 放進冰箱
// - 同一個條碼要先離開畫面一下、再掃到才算第二包（拿著不動不會一直加）
// - 相機打不開（不是 HTTPS、沒給權限、沒有相機）：改拍一張條碼照片，或直接輸入條碼數字
// - 查不到的商品在清單上留空讓使用者填；放進冰箱時記住「條碼 → 名稱」，下次掃就認得
import { useEffect, useRef, useState } from 'react';
import { CameraOff, ImageUp, ScanBarcode, Search, X } from 'lucide-react';
import { lookupBarcode, rememberBarcodes } from '../api';
import { cameraSupported, detectCode, getDetector } from '../barcode';
import { useOriginFrom, usePresence } from '../hooks';
import VisionItemsEditor from './VisionItemsEditor';

const SAME_CODE_GAP_MS = 1500;

// 掃到的條碼（可能合併成一行、掃了好幾次）→ 要記住的對應；一行只有一種條碼時才知道一包多少
function learnedMappings(items) {
  return items.flatMap((it) => {
    const scans = it.codes || [];
    const codes = [...new Set(scans)];
    const perPack = codes.length === 1 ? Number(it.amount) / scans.length : null;
    return codes.map(code => ({
      code, name: it.name, unit: it.unit, amount: Number.isFinite(perPack) && perPack > 0 ? perPack : null,
    }));
  });
}

export default function BarcodeDialog({ open, anchor, onClose, onConfirm }) {
  const [mounted, state] = usePresence(open);
  const active = mounted && open;
  const panelRef = useRef(null);
  const videoRef = useRef(null);
  const fileRef = useRef(null);
  const [items, setItems] = useState([]);
  const [batch, setBatch] = useState(0);
  const [status, setStatus] = useState('');
  const [pending, setPending] = useState(0);
  const [cam, setCam] = useState(cameraSupported ? 'starting' : 'unsupported');   // starting | on | denied | error | unsupported
  const [manual, setManual] = useState('');
  useOriginFrom(panelRef, anchor, mounted);

  // 每次打開都是新的一批
  useEffect(() => {
    if (!open) return;
    setItems([]);
    setStatus('');
    setManual('');
    setBatch(b => b + 1);
  }, [open]);

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  const handleCode = async (raw) => {
    navigator.vibrate?.(40);
    setPending(n => n + 1);
    try {
      const r = await lookupBarcode(raw);
      const item = r.found
        ? {
          name: r.name, amount: String(r.amount), unit: r.unit, shelf_days: r.shelf_days, codes: [r.code],
          note: r.source === 'mine' ? '用你上次取的名稱' : (r.product && r.product !== r.name ? `掃到：${r.product}` : ''),
        }
        : { name: '', amount: '1', unit: '個', codes: [r.code], note: `條碼 ${r.code}：${r.message}` };
      setItems(its => [...its, item]);
      setStatus(r.found ? `已加入「${r.name}」` : `條碼 ${r.code} 查不到，請在清單裡填上名稱`);
    } catch (e) {
      setStatus(e.message);
    } finally {
      setPending(n => n - 1);
    }
  };
  const handleCodeRef = useRef(handleCode);
  handleCodeRef.current = handleCode;

  // 相機：開著彈窗就一直掃，關掉就釋放鏡頭
  useEffect(() => {
    if (!active || !cameraSupported) return undefined;
    let stopped = false;
    let stream = null;
    let timer = 0;
    const last = { code: null, at: 0 };
    setCam('starting');
    (async () => {
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' } }, audio: false });
        const video = videoRef.current;
        if (stopped || !video) return;
        video.srcObject = stream;
        await video.play();
        await getDetector();
        if (stopped) return;
        setCam('on');
        const tick = async () => {
          if (stopped) return;
          try {
            const code = video.readyState >= 2 ? await detectCode(video) : null;
            const now = Date.now();
            if (code) {
              if (code !== last.code || now - last.at > SAME_CODE_GAP_MS) handleCodeRef.current(code);
              last.code = code;
              last.at = now;
            }
          } catch { /* 這一格辨識失敗就略過 */ }
          timer = setTimeout(tick, 200);
        };
        tick();
      } catch (e) {
        if (!stopped) setCam(e?.name === 'NotAllowedError' ? 'denied' : 'error');
      }
    })();
    return () => {
      stopped = true;
      clearTimeout(timer);
      stream?.getTracks().forEach(t => t.stop());
    };
  }, [active]);

  const scanPhoto = async (file) => {
    if (!file) return;
    setStatus('找條碼中…');
    try {
      const code = await detectCode(await createImageBitmap(file));
      if (code) handleCode(code);
      else setStatus('照片裡找不到條碼：靠近一點、讓條碼清楚又不反光再拍一次');
    } catch {
      setStatus('讀取照片失敗，可以直接輸入條碼數字');
    }
  };

  const submitManual = (e) => {
    e.preventDefault();
    const code = manual.replace(/\D/g, '');
    if (!code) return;
    setManual('');
    handleCode(code);
  };

  const confirm = async (rows) => {
    await onConfirm(rows);
    const learned = learnedMappings(rows);
    if (learned.length) rememberBarcodes(learned).catch(() => { /* 記不住只是下次要再填，不影響這次 */ });
  };

  if (!mounted) return null;
  const camVisible = cameraSupported && (cam === 'starting' || cam === 'on');
  const camProblem = {
    unsupported: '這個瀏覽器（或不是 HTTPS 連線）打不開相機',
    denied: '沒有相機權限，可以到瀏覽器設定允許，或改用下面的方法',
    error: '相機打不開，可以改用下面的方法',
  }[cam];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      {/* 清單上已經有東西時，點到外面不關（避免掃好的東西不見） */}
      <div className="absolute inset-0 scrim scrim-fade" data-state={state} onClick={() => { if (!items.length) onClose(); }} />
      <div ref={panelRef} role="dialog" aria-modal="true" aria-label="掃條碼放進冰箱" data-state={state}
        className="materialize relative w-full max-w-md max-h-[calc(100dvh-2rem)] overflow-y-auto material-thick bg-slate-900 rounded-3xl p-5">
        <div className="flex items-start justify-between mb-4">
          <div>
            <h3 className="text-lg font-semibold text-slate-100">掃條碼</h3>
            <p className="text-xs text-slate-400 mt-0.5">把商品條碼對準框框，可以一樣接一樣掃；掃完確認數量和到期日再放進冰箱</p>
          </div>
          <button onClick={onClose} aria-label="關閉" className="w-9 h-9 -mr-1 rounded-full grid place-items-center bg-slate-800/70 hover:bg-slate-700 text-slate-300"><X className="size-4" /></button>
        </div>

        {camVisible ? (
          <div className="relative aspect-video rounded-2xl overflow-hidden bg-black">
            <video ref={videoRef} muted playsInline className="w-full h-full object-cover" aria-label="相機畫面" />
            <div aria-hidden="true" className="absolute inset-x-[12%] top-1/2 -translate-y-1/2 h-[42%] rounded-xl border-2 border-emerald-400/80 shadow-[0_0_0_100vmax_rgba(0,0,0,0.35)]" />
            {cam === 'starting' && (
              <p className="absolute inset-0 grid place-items-center text-sm text-slate-300">開啟相機中…</p>
            )}
          </div>
        ) : (
          <div className="rounded-2xl bg-slate-800/50 p-4">
            <p className="flex items-start gap-2 text-xs text-slate-400">
              <CameraOff className="size-4 shrink-0 mt-px" strokeWidth={1.75} aria-hidden="true" />{camProblem}
            </p>
            <input ref={fileRef} type="file" accept="image/*" capture="environment" className="hidden"
              onChange={e => { scanPhoto(e.target.files?.[0]); e.target.value = ''; }} />
            <button onClick={() => fileRef.current?.click()}
              className="mt-3 w-full h-11 bg-emerald-500 hover:brightness-110 text-on-accent text-sm font-semibold rounded-2xl inline-flex items-center justify-center gap-1.5">
              <ImageUp className="size-4" strokeWidth={2} />拍條碼照片
            </button>
          </div>
        )}

        <form onSubmit={submitManual} className="mt-3 flex items-center gap-2">
          <ScanBarcode className="size-4 shrink-0 text-slate-500 ml-1" strokeWidth={1.75} aria-hidden="true" />
          <input
            value={manual}
            onChange={e => setManual(e.target.value)}
            inputMode="numeric"
            autoComplete="off"
            placeholder="或輸入條碼數字（8–13 碼）"
            aria-label="條碼數字"
            className="flex-1 min-w-0 h-9 text-sm bg-slate-950/60 rounded-xl px-2.5 text-slate-100 placeholder-slate-500 border border-slate-700/60 focus:outline-none focus:border-emerald-500/60 tabular-nums"
          />
          <button type="submit" disabled={!manual.trim()} aria-label="查詢條碼"
            className="shrink-0 h-9 px-3 rounded-full bg-slate-800/80 hover:bg-slate-700 disabled:opacity-40 text-xs font-semibold text-slate-200 inline-flex items-center gap-1">
            <Search className="size-3.5" strokeWidth={2} />查詢
          </button>
        </form>

        <p className="text-xs text-slate-400 mt-3 min-h-4" role="status" aria-live="polite">
          {pending > 0 ? '查詢商品中…' : status}
        </p>

        {items.length > 0 && (
          <div className="mt-3 max-h-[40vh] overflow-y-auto scroll-edges -mx-1 px-1 py-1">
            <VisionItemsEditor key={batch} items={items} onConfirm={confirm} confirmLabel="放進冰箱" />
          </div>
        )}
      </div>
    </div>
  );
}
