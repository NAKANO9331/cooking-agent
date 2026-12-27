// 照片辨識清單的合併規則：同名同單位 → 一行、數量相加（後端 app/intake/vision.py 的 merge_items 是同一套規則）
// 到期日：合併時取較早的那個（寧可早點提醒）；後端給的是「還能放幾天」shelf_days，表單上顯示成日期
// 掃條碼的清單也用這套（每項多帶 codes：掃到的條碼，一次一筆）

function fmtAmount(n) {
  const v = Number(n);
  return Number.isFinite(v) ? String(Math.round(v * 100) / 100) : String(n ?? '');
}

const pad = (n) => String(n).padStart(2, '0');
const toISODate = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

function startOfToday() {
  const d = new Date();
  d.setHours(0, 0, 0, 0);
  return d;
}

export function todayISO() {
  return toISODate(startOfToday());
}

// 還能放幾天 → 到期日（YYYY-MM-DD，本地時間）
export function daysToDate(days) {
  const n = Number(days);
  if (days === null || days === undefined || days === '' || !Number.isFinite(n)) return '';
  const d = startOfToday();
  d.setDate(d.getDate() + Math.max(0, Math.round(n)));
  return toISODate(d);
}

// 到期日 → 還剩幾天（今天到期 = 0）；格式不對回傳 null
export function dateToDays(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '');
  if (!m) return null;
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return Math.round((d - startOfToday()) / 86400000);
}

const earlier = (a, b) => {
  if (a === undefined || a === null || a === '') return b;
  if (b === undefined || b === null || b === '') return a;
  return a < b ? a : b;   // 天數比數字、日期字串 YYYY-MM-DD 直接比字典序
};

export function mergeItems(items) {
  const map = new Map();
  for (const it of items) {
    const name = (it.name || '').trim();
    const unit = (it.unit || '').trim();
    if (!name) continue;
    const key = `${name}\u0000${unit}`;
    const amount = Number(it.amount);
    const prev = map.get(key);
    if (prev) {
      const sum = Number(prev.amount) + (Number.isFinite(amount) ? amount : 0);
      prev.amount = fmtAmount(sum);
      if ('shelf_days' in it || 'shelf_days' in prev) prev.shelf_days = earlier(prev.shelf_days, it.shelf_days);
      if ('expire' in it || 'expire' in prev) prev.expire = earlier(prev.expire, it.expire);
      // 掃條碼：每掃一次記一筆條碼，合併後都留著（放進冰箱時要記住每個條碼對應的名稱）
      if (it.codes || prev.codes) prev.codes = [...(prev.codes || []), ...(it.codes || [])];
    } else {
      map.set(key, { ...it, name, unit, amount: Number.isFinite(amount) ? fmtAmount(amount) : String(it.amount ?? '') });
    }
  }
  return [...map.values()];
}
