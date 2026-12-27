// 流暢互動的基礎工具（依 SKILL.md：Apple Designing Fluid Interfaces 的網頁版）
// - 彈簧用 Apple 的兩個參數：damping（阻尼比，1 = 不回彈）與 response（反應時間，秒）
// - 每次都從「畫面上的當前值」出發、保留當前速度 → 可以隨時抓住、反向，不會跳動
// - 手勢放開時把手指速度交給彈簧，並用動量投射決定落點
// - 使用者開啟「減少動態效果」時，彈簧直接到位（由呼叫端改用淡入淡出）

const reduceQuery = typeof window !== 'undefined' && window.matchMedia
  ? window.matchMedia('(prefers-reduced-motion: reduce)')
  : null;

export const prefersReducedMotion = () => !!reduceQuery?.matches;

export const SPRINGS = {
  default: { damping: 1, response: 0.35 },   // 一般 UI：臨界阻尼，不回彈
  move: { damping: 1, response: 0.4 },       // 位移、換頁
  flick: { damping: 0.8, response: 0.3 },    // 手勢甩出去後：帶一點回彈
};

/**
 * 建立一個彈簧數值。onUpdate(value) 每一幀呼叫（直接改 style，不經 React 重繪）
 * precision：到位判定的精度（px 用 0.1；透明度等 0–1 數值用 0.001）
 */
export function createSpring(initial, onUpdate, { precision = 0.1 } = {}) {
  let value = initial;
  let velocity = 0;
  let target = initial;
  let config = SPRINGS.default;
  let raf = 0;
  let last = 0;
  let onRest = null;

  const frame = (now) => {
    const dt = Math.min(0.064, (now - last) / 1000);   // 分頁切走再回來時不要一次跳太遠
    last = now;
    const k = (2 * Math.PI / config.response) ** 2;     // 剛度
    const c = (4 * Math.PI * config.damping) / config.response;  // 阻尼係數（質量 = 1）
    const steps = Math.max(1, Math.ceil(dt / 0.004));
    const h = dt / steps;
    for (let i = 0; i < steps; i++) {                  // 半隱式 Euler，小步長保持穩定
      velocity += (-k * (value - target) - c * velocity) * h;
      value += velocity * h;
    }
    if (Math.abs(value - target) < precision && Math.abs(velocity) < precision * 10) {
      value = target;
      velocity = 0;
      raf = 0;
      onUpdate(value);
      const cb = onRest;
      onRest = null;
      cb?.();
      return;
    }
    onUpdate(value);
    raf = requestAnimationFrame(frame);
  };

  return {
    get value() { return value; },
    get velocity() { return velocity; },
    get target() { return target; },
    get isAnimating() { return raf !== 0; },
    /** 換目標：保留目前位置與速度；給 velocity（單位/秒）時用它接手（手勢交接） */
    to(next, opts = {}) {
      target = next;
      config = opts.config || SPRINGS.default;
      if (opts.velocity !== undefined) velocity = opts.velocity;
      onRest = opts.onRest || null;
      if (prefersReducedMotion() || opts.immediate) {
        this.set(next);
        const cb = onRest;
        onRest = null;
        cb?.();
        return;
      }
      if (!raf) {
        last = performance.now();
        raf = requestAnimationFrame(frame);
      }
    },
    /** 直接設值（拖曳中 1:1 跟手、或初始化） */
    set(next) {
      this.stop();
      value = next;
      target = next;
      velocity = 0;
      onUpdate(value);
    },
    /** 停在畫面上的當前值（使用者抓住移動中的元素時） */
    stop() {
      if (raf) cancelAnimationFrame(raf);
      raf = 0;
      onRest = null;
    },
  };
}

/** 記錄最近 100ms 的指標位置，放開時算出速度（px/s） */
export function createVelocityTracker() {
  const points = [];
  return {
    add(x, t = performance.now()) {
      points.push({ x, t });
      while (points.length > 2 && t - points[0].t > 100) points.shift();
    },
    velocity() {
      if (points.length < 2) return 0;
      const a = points[0];
      const b = points[points.length - 1];
      const dt = (b.t - a.t) / 1000;
      return dt > 0 ? (b.x - a.x) / dt : 0;
    },
    reset() { points.length = 0; },
  };
}

/** 動量投射：以目前速度滑行到停下會走多遠（Apple 範例程式碼的指數衰減公式） */
export function project(velocity, decelerationRate = 0.998) {
  return ((velocity / 1000) * decelerationRate) / (1 - decelerationRate);
}

/** 橡皮筋：超出邊界越多，跟手越少（不是硬停） */
export function rubberband(overshoot, dimension, constant = 0.55) {
  return (overshoot * dimension * constant) / (dimension + constant * Math.abs(overshoot));
}

/** 觸覺回饋：只留給有意義的時刻（完成、吸附、計時結束） */
export function haptic(pattern = 10) {
  try { navigator.vibrate?.(pattern); } catch (e) { /* 不支援就算了 */ }
}

/**
 * 水平拖曳手勢（Pointer Events）：
 * - 先移動 10px 且水平大於垂直才接管（不搶垂直捲動），接管後 setPointerCapture 1:1 跟手
 * - onStart() 回傳起始值（呼叫端在這裡停下彈簧、讀畫面上的當前值）
 * - onMove(dx)、onEnd(dx, velocity)；拖曳過後會吞掉那次 click，避免誤觸
 */
export function attachHorizontalDrag(el, { onStart, onMove, onEnd, enabled = () => true }) {
  let start = null;
  let dragging = false;
  let lastDx = 0;
  let suppressClick = false;
  const tracker = createVelocityTracker();

  const down = (e) => {
    if (!enabled() || (e.pointerType === 'mouse' && e.button !== 0)) return;
    if (e.target.closest('input, textarea, select, [data-no-drag]')) return;
    start = { x: e.clientX, y: e.clientY, id: e.pointerId };
    dragging = false;
    suppressClick = false;
  };
  const move = (e) => {
    if (!start || e.pointerId !== start.id) return;
    const dx = e.clientX - start.x;
    const dy = e.clientY - start.y;
    if (!dragging) {
      if (Math.abs(dy) > 10 && Math.abs(dy) > Math.abs(dx)) { start = null; return; }  // 使用者要捲動
      if (Math.abs(dx) < 10) return;
      dragging = true;
      el.setPointerCapture(e.pointerId);
      onStart();
      tracker.reset();
    }
    tracker.add(e.clientX);
    lastDx = dx;
    onMove(dx);
  };
  const up = (e) => {
    if (!start || e.pointerId !== start.id) return;
    if (dragging) {
      tracker.add(e.clientX);
      onEnd(e.clientX - start.x, tracker.velocity());
      suppressClick = true;
    }
    start = null;
    dragging = false;
  };
  const cancel = () => {
    if (dragging) onEnd(lastDx, 0);   // 被瀏覽器接走（例如開始捲動）：停在原地，不甩出去
    start = null;
    dragging = false;
  };
  const click = (e) => {
    if (suppressClick) { e.stopPropagation(); e.preventDefault(); suppressClick = false; }
  };
  el.addEventListener('pointerdown', down);
  el.addEventListener('pointermove', move);
  el.addEventListener('pointerup', up);
  el.addEventListener('pointercancel', cancel);
  el.addEventListener('click', click, true);
  return () => {
    el.removeEventListener('pointerdown', down);
    el.removeEventListener('pointermove', move);
    el.removeEventListener('pointerup', up);
    el.removeEventListener('pointercancel', cancel);
    el.removeEventListener('click', click, true);
  };
}
