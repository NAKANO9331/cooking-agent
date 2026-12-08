// 掃條碼：只認商品條碼（EAN-13 / EAN-8 / UPC），不認 QR code
// 瀏覽器原生 BarcodeDetector（Android Chrome）優先；沒有的（iOS Safari、多數桌機）改用 zxing-wasm 版
// wasm 跟著前端一起打包、不從 CDN 抓，第一次掃描時才載入（約 1MB）
const FORMATS = ['ean_13', 'ean_8', 'upc_a', 'upc_e'];

let detectorPromise = null;

async function createDetector() {
  if ('BarcodeDetector' in window) {
    try {
      const supported = await window.BarcodeDetector.getSupportedFormats();
      const formats = FORMATS.filter(f => supported.includes(f));
      if (formats.length) return new window.BarcodeDetector({ formats });
    } catch { /* 原生的不能用，改用 wasm 版 */ }
  }
  const [{ BarcodeDetector, prepareZXingModule }, { default: wasmUrl }] = await Promise.all([
    import('barcode-detector/ponyfill'),
    import('zxing-wasm/reader/zxing_reader.wasm?url'),
  ]);
  prepareZXingModule({
    overrides: { locateFile: (path, prefix) => (path.endsWith('.wasm') ? wasmUrl : prefix + path) },
  });
  return new BarcodeDetector({ formats: FORMATS });
}

export function getDetector() {
  if (!detectorPromise) {
    detectorPromise = createDetector();
    detectorPromise.catch(() => { detectorPromise = null; });   // 載入失敗下次再試
  }
  return detectorPromise;
}

// 影像（video / ImageBitmap）裡的第一個條碼數字；沒有回傳 null
export async function detectCode(source) {
  const detector = await getDetector();
  const found = await detector.detect(source);
  return found.find(b => /^\d{8,14}$/.test(b.rawValue))?.rawValue ?? null;
}

// 相機要 HTTPS（或 localhost）才能開
export const cameraSupported = typeof navigator !== 'undefined'
  && !!navigator.mediaDevices?.getUserMedia && typeof window !== 'undefined' && window.isSecureContext;
