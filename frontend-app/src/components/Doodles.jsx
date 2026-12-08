// 手繪風插圖：Logo（戴廚師帽的貓頭，純線條）、主角橘貓（長毛、耳尖簇毛，有待機動畫）、食材小圖、入口圖示
// 線條一律用 --line（咖啡色），帶一點抖動濾鏡做出手繪感；動畫樣式在 index.css（.cat-*）
import { useId } from 'react';

const LINE = 'var(--line)';
const CAT = 'var(--cat)';
const CAT_DARK = 'var(--cat-dark)';
const CREAM = '#fffaf0';

// 手繪抖動：讓直線、圓弧有一點不規則
function Wobble({ id, scale = 2.2 }) {
  return (
    <filter id={id} x="-5%" y="-5%" width="110%" height="110%">
      <feTurbulence type="fractalNoise" baseFrequency="0.018" numOctaves="1" seed="7" />
      <feDisplacementMap in="SourceGraphic" scale={scale} />
    </filter>
  );
}

// ---------- Logo：戴廚師帽的貓頭（純線條，跟著文字顏色） ----------
export function CatLogo({ className = 'size-9', title = '回首頁' }) {
  return (
    <svg viewBox="0 0 48 48" className={className} fill="none" stroke="currentColor" strokeWidth="2.2"
      strokeLinecap="round" strokeLinejoin="round" role="img" aria-label={title}>
      {/* 耳朵 */}
      <path d="M12.5 24 L11 13.5 L18.5 19" />
      <path d="M35.5 24 L37 13.5 L29.5 19" />
      {/* 臉（兩頰有一點毛） */}
      <path d="M11.5 27 C 11 21, 16.5 18.5, 24 18.5 C 31.5 18.5, 37 21, 36.5 27 l 2.5 1.6 l -2.6 .9 l 1.6 2.2 l -2.9 .1 C 33 37.5, 15 37.5, 13.9 31.8 l -2.9 -.1 l 1.6 -2.2 l -2.6 -.9 Z" />
      {/* 廚師帽 */}
      <path d="M17.5 18.6 L17.5 14 C 13.4 13.6, 13 7.6, 17.6 7.4 C 18.2 3.2, 23.6 2.4, 25.2 5.6 C 27.8 2.6, 33.6 4.4, 32 8.8 C 35.8 9.6, 35 14.2, 30.5 14 L 30.5 18.6" />
      <path d="M17.5 14.2 L30.5 14.2" />
      {/* 眼睛、鼻子、嘴 */}
      <path d="M18 26.2 q 1.6 -1.8 3.2 0" />
      <path d="M26.8 26.2 q 1.6 -1.8 3.2 0" />
      <path d="M22.8 29.6 L25.2 29.6 L24 31 Z" />
      <path d="M24 31 q -1.3 1.8 -2.8 .9 M24 31 q 1.3 1.8 2.8 .9" />
      {/* 鬍鬚 */}
      <path d="M6.5 28.8 L12 29.6 M7 32.6 L12.4 31.8 M41.5 28.8 L36 29.6 M41 32.6 L35.6 31.8" strokeWidth="1.6" />
    </svg>
  );
}

// ---------- 食材小圖 ----------
const label = { fontFamily: 'var(--font-hand)', fontSize: 12, fill: LINE, stroke: 'none', letterSpacing: 1 };

function Squiggle({ d }) {
  return <path d={d} strokeWidth="1.6" fill="none" />;
}

function Egg() {
  return (
    <g>
      <path d="M-20 0 C-22 -14 -6 -20 4 -16 C16 -21 25 -8 20 2 C24 14 6 20 -4 16 C-16 20 -23 10 -20 0 Z" fill={CREAM} />
      <circle cx="0" cy="0" r="8" fill="#f6c453" />
      <path d="M-3 -4 q 2 -2 4 -1" strokeWidth="1.6" />
    </g>
  );
}

function RiceBowl() {
  return (
    <g>
      <path className="steam" style={{ animationDelay: '0s' }} d="M-7 -20 q -4 -5 0 -10 q 4 -5 0 -10" strokeWidth="2" fill="none" />
      <path className="steam" style={{ animationDelay: '0.8s' }} d="M3 -20 q -4 -5 0 -10 q 4 -5 0 -10" strokeWidth="2" fill="none" />
      <path d="M6 -10 L26 -28 M10 -8 L30 -24" strokeWidth="2.4" />
      <path d="M-20 -3 C-16 -13 16 -13 20 -3 Z" fill={CREAM} />
      <path d="M-23 -3 L23 -3 C21 13 11 19 0 19 C-11 19 -21 13 -23 -3 Z" fill="#fdf6ea" />
      <path d="M-17 7 L17 7" strokeWidth="1.6" />
      <path d="M-7 19 L-6 23 L6 23 L7 19" />
    </g>
  );
}

function Tomato() {
  return (
    <g>
      <path d="M0 -14 C14 -15 19 -3 17 6 C15 15 7 19 0 19 C-7 19 -15 15 -17 6 C-19 -3 -14 -15 0 -14 Z" fill="#e8806a" />
      <path d="M0 -14 L-7 -19 L-3 -12 L-10 -10 L-1 -10 L0 -4 L2 -10 L10 -10 L4 -13 L7 -19 Z" fill="#9bb070" strokeWidth="2" />
      <path d="M0 -14 L1 -21" strokeWidth="2.2" />
      <path d="M-10 2 q 0 -6 5 -9" strokeWidth="1.8" stroke={CREAM} />
    </g>
  );
}

function Fish() {
  return (
    <g>
      <path d="M-24 0 C-14 -14 10 -14 17 0 C10 14 -14 14 -24 0 Z" fill="#b9cfd3" />
      <path d="M16 0 L29 -10 L27 0 L29 10 Z" fill="#b9cfd3" />
      <circle cx="-14" cy="-2" r="2.2" fill={LINE} stroke="none" />
      <path d="M-8 -7 q 4 7 0 14" strokeWidth="1.8" />
      <path d="M-1 -3 l3 3 l-3 3 M5 -3 l3 3 l-3 3" strokeWidth="1.5" />
    </g>
  );
}

function Mushroom() {
  return (
    <g>
      <path d="M-7 1 L-6 17 L6 17 L7 1" fill={CREAM} />
      <path d="M-20 2 C-20 -18 20 -18 20 2 Z" fill="#c98b5f" />
      <circle cx="-8" cy="-6" r="2.6" fill={CREAM} strokeWidth="1.4" />
      <circle cx="5" cy="-9" r="2" fill={CREAM} strokeWidth="1.4" />
      <circle cx="11" cy="-2" r="1.6" fill={CREAM} strokeWidth="1.4" />
    </g>
  );
}

function Carrot() {
  return (
    <g>
      <path d="M-4 -12 C-10 -22 -14 -18 -12 -24 M0 -12 C0 -24 4 -26 2 -30 M4 -12 C10 -22 16 -20 14 -26" strokeWidth="2.2" stroke="#6f8a45" />
      <path d="M-8 -12 L8 -12 C8 4 3 16 0 22 C-3 16 -8 4 -8 -12 Z" fill="#f0a05a" />
      <path d="M-6 -3 l5 0 M2 5 l4 0 M-4 12 l3 0" strokeWidth="1.6" />
    </g>
  );
}

const FOODS = [
  { C: Egg, x: 58, y: 70, text: 'EGG', lx: 20, ly: -24, sq: 'M18 -18 q 4 -6 10 -4', delay: '0s' },
  { C: RiceBowl, x: 304, y: 74, text: 'RICE', lx: -16, ly: 42, sq: 'M-2 26 q -4 4 0 6', delay: '0.6s' },
  { C: Tomato, x: 40, y: 186, text: 'TOMATO', lx: -18, ly: 36, sq: 'M-2 22 q -4 6 0 8', delay: '1.2s' },
  { C: Fish, x: 318, y: 178, text: 'FISH', lx: -10, ly: -22, sq: 'M2 -12 q 4 -4 2 -6', delay: '1.8s' },
  { C: Mushroom, x: 50, y: 290, text: 'MUSHROOM', lx: -30, ly: -24, sq: 'M-6 -14 q -2 -4 2 -6', delay: '0.9s' },
  { C: Carrot, x: 330, y: 288, text: 'CARROT', lx: -62, ly: 28, sq: 'M-8 20 q -6 4 -10 2', delay: '1.5s' },
];

// ---------- 主角：橘貓（長毛、耳尖簇毛、白圍兜、戴小廚師帽） ----------
function OrangeCat() {
  return (
    <g className="cat-part cat-breathe">
      {/* 尾巴（在身體後面） */}
      <g className="cat-part cat-tail">
        <path d="M228 292 C262 296 292 280 296 248 C299 226 290 210 280 206 C272 204 267 212 273 220 C282 232 276 262 250 270 C240 273 230 276 226 280 Z" fill={CAT} />
        <path d="M282 222 q 8 2 10 -4 M286 244 q 8 4 9 -2 M274 266 q 6 6 10 2" stroke={CAT_DARK} strokeWidth="3" fill="none" />
        <path d="M280 206 l -2 -6 M286 210 l 3 -5" strokeWidth="2" />
      </g>

      {/* 身體 */}
      <path d="M128 297 C114 262 117 222 140 198 L220 198 C243 222 246 262 232 297 Z" fill={CAT} />
      <path d="M121 244 l -7 6 l 8 2 M118 262 l -6 5 l 7 2 M239 244 l 7 6 l -8 2 M242 262 l 6 5 l -7 2" strokeWidth="2.2" fill="none" />
      <path d="M134 236 q 9 5 16 0 M131 258 q 9 5 16 0 M226 236 q -9 5 -16 0 M229 258 q -9 5 -16 0" stroke={CAT_DARK} strokeWidth="3" fill="none" />
      {/* 後腿 */}
      <path d="M138 288 q 4 -28 28 -32 M222 288 q -4 -28 -28 -32" strokeWidth="2.4" fill="none" />
      {/* 白圍兜（長毛的胸口） */}
      <path d="M142 198 Q180 189 218 198 L212 226 q -5.5 10 -11 0 q -5.5 10 -11 0 q -5.5 10 -11 0 q -5.5 10 -11 0 q -5.5 10 -11 0 q -5.5 10 -11 0 Z" fill={CREAM} />
      <path d="M180 236 L180 290" strokeWidth="2.4" />
      {/* 前腳 */}
      <ellipse cx="161" cy="294" rx="17" ry="10" fill={CREAM} />
      <ellipse cx="199" cy="294" rx="17" ry="10" fill={CREAM} />
      <path d="M156 289 l0 6 M166 289 l0 6 M194 289 l0 6 M204 289 l0 6" strokeWidth="1.8" />

      {/* 頭（會輕輕歪頭） */}
      <g transform="translate(0 18)">
      <g className="cat-part cat-head">
        {/* 左耳 */}
        <path d="M124 114 L117 57 L162 90 Z" fill={CAT} />
        <path d="M129 105 L124 71 L151 91 Z" fill="#f2b8a6" strokeWidth="2" />
        <path d="M117 57 l -4 -10 M117 57 l 3 -9" strokeWidth="2" />
        {/* 右耳（偶爾抖一下） */}
        <g className="cat-part cat-ear">
          <path d="M236 114 L243 57 L198 90 Z" fill={CAT} />
          <path d="M231 105 L236 71 L209 91 Z" fill="#f2b8a6" strokeWidth="2" />
          <path d="M243 57 l 4 -10 M243 57 l -3 -9" strokeWidth="2" />
        </g>
        {/* 臉：兩頰長毛 */}
        <path d="M116 140 C112 102 140 82 180 82 C220 82 248 102 244 140 l 10 6 l -10 3 l 7 8 l -12 0 C226 178 134 178 125 157 l -12 0 l 7 -8 l -10 -3 Z" fill={CAT} />
        {/* 額頭 M 字虎斑、臉頰條紋 */}
        <path d="M170 97 l 2 12 M180 95 l 0 14 M190 97 l -2 12" stroke={CAT_DARK} strokeWidth="3.2" />
        <path d="M120 128 l 14 2 M121 138 l 13 -1 M240 128 l -14 2 M239 138 l -13 -1" stroke={CAT_DARK} strokeWidth="3" />
        {/* 嘴邊白毛 */}
        <ellipse cx="180" cy="151" rx="25" ry="15" fill={CREAM} stroke="none" />
        <path d="M172 171 l 4 4 l 4 -3 l 4 3 l 4 -4" strokeWidth="2" fill="none" />
        {/* 腮紅 */}
        <ellipse cx="139" cy="151" rx="9" ry="5" fill="#f2a0a0" opacity="0.45" stroke="none" />
        <ellipse cx="221" cy="151" rx="9" ry="5" fill="#f2a0a0" opacity="0.45" stroke="none" />
        {/* 眼睛（會眨眼） */}
        {[155, 205].map(cx => (
          <g key={cx} className="cat-part cat-blink">
            <circle cx={cx} cy="127" r="13" fill="#c9b458" />
            <circle cx={cx} cy="128" r="9" fill="#2b1a0c" stroke="none" />
            <circle cx={cx - 4} cy="122" r="3.6" fill="#fff" stroke="none" />
            <circle cx={cx + 4} cy="132" r="1.6" fill="#fff" stroke="none" />
          </g>
        ))}
        {/* 鼻子、嘴、鬍鬚 */}
        <path d="M175 144 L185 144 L180 150 Z" fill="#e99a98" strokeWidth="2" />
        <path d="M180 150 q -5 7 -11 2 M180 150 q 5 7 11 2" strokeWidth="2.2" fill="none" />
        <path d="M157 150 L121 146 M157 155 L123 161 M203 150 L239 146 M203 155 L237 161" strokeWidth="1.8" />
        {/* 小廚師帽 */}
        <g className="cat-part cat-hat">
          <path d="M160 76 C147 74 146 55 160 53 C160 39 179 35 185 46 C191 35 212 39 209 54 C222 56 220 75 206 76 Z" fill={CREAM} />
          <path d="M159 74 L207 74 L206 89 L160 89 Z" fill={CREAM} />
          <path d="M174 74 L176 59 M191 74 L190 57" strokeWidth="2" />
        </g>
      </g>
      </g>
    </g>
  );
}

// 首頁主插圖：橘貓 + 四周的食材小圖
export function CatScene({ className = '', hop = false, onAnimationEnd }) {
  const fid = `wobble-${useId().replace(/:/g, '')}`;
  return (
    <svg viewBox="0 0 360 330" className={className} role="img" aria-label="戴廚師帽的橘貓，旁邊有雞蛋、米飯、番茄、魚、香菇和紅蘿蔔">
      <defs><Wobble id={fid} /></defs>
      <g filter={`url(#${fid})`} stroke={LINE} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
        {FOODS.map(({ C, x, y, text, lx, ly, sq, delay }) => (
          <g key={text} transform={`translate(${x} ${y})`}>
            <g className="cat-part doodle-float" style={{ animationDelay: delay, transformOrigin: 'center' }}>
              <C />
              <Squiggle d={sq} />
              <text x={lx} y={ly} style={label}>{text}</text>
            </g>
          </g>
        ))}
        <ellipse cx="180" cy="303" rx="96" ry="8" fill={LINE} opacity="0.1" stroke="none" />
        <g className={hop ? 'cat-hop' : ''} style={{ transformBox: 'fill-box', transformOrigin: '50% 100%' }} onAnimationEnd={onAnimationEnd}>
          <OrangeCat />
        </g>
      </g>
    </svg>
  );
}

// ---------- 入口圖示 ----------
export function FridgeDoodle({ className = 'size-16' }) {
  const fid = `wobble-${useId().replace(/:/g, '')}`;
  return (
    <svg viewBox="0 0 80 80" className={className} aria-hidden="true">
      <defs><Wobble id={fid} scale={1.6} /></defs>
      <g filter={`url(#${fid})`} stroke={LINE} strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" fill="none">
        <rect x="20" y="10" width="38" height="60" rx="7" fill={CREAM} />
        <path d="M20 32 L58 32" />
        <path d="M27 18 L27 26 M27 39 L27 50" strokeWidth="3" />
        <path d="M24 70 L24 74 M54 70 L54 74" />
        {/* 門上的貼紙：小愛心 */}
        <path d="M44 48 c -3 -4 -9 -1 -6 3 l 6 5 l 6 -5 c 3 -4 -3 -7 -6 -3 Z" fill="#f2b8a6" strokeWidth="2" />
        <path d="M62 14 l 5 -4 M64 20 l 6 -1 M61 9 l 1 -6" strokeWidth="2" />
      </g>
    </svg>
  );
}

export function BasketDoodle({ className = 'size-16' }) {
  const fid = `wobble-${useId().replace(/:/g, '')}`;
  return (
    <svg viewBox="0 0 80 80" className={className} aria-hidden="true">
      <defs><Wobble id={fid} scale={1.6} /></defs>
      <g filter={`url(#${fid})`} stroke={LINE} strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" fill="none">
        {/* 冒出籃子的蔬菜 */}
        <path d="M30 36 C26 22 30 14 36 12 C38 20 36 30 34 36" fill="#9bb070" />
        <path d="M44 36 C42 26 46 18 54 16 C56 24 52 32 48 36" fill="#f0a05a" />
        <circle cx="40" cy="31" r="7" fill="#e8806a" />
        <path d="M14 36 L66 36 L60 66 C59 69 57 70 54 70 L26 70 C23 70 21 69 20 66 Z" fill={CREAM} />
        <path d="M18 46 L62 46 M20 56 L60 56 M32 36 L34 70 M48 36 L46 70" strokeWidth="2" />
        <path d="M22 36 C22 18 58 18 58 36" />
        <path d="M66 18 l 6 -3 M68 26 l 6 1" strokeWidth="2" />
      </g>
    </svg>
  );
}

// 橫幅右邊的大廚帽（奶油色線條）
export function ChefHatDoodle({ className = 'size-20' }) {
  return (
    <svg viewBox="0 0 80 80" className={className} aria-hidden="true" fill="none" stroke="currentColor"
      strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round">
      <path d="M22 50 C10 48 9 28 22 27 C21 13 38 8 42 18 C47 7 66 12 62 27 C74 29 72 48 60 50 Z" />
      <path d="M22 50 L60 50 L59 64 L23 64 Z" />
      <path d="M35 50 L36 36 M47 50 L46 34" />
      <path d="M38 56 c -2 -3 -7 -1 -5 2 l 5 4 l 5 -4 c 2 -3 -3 -5 -5 -2 Z" fill="currentColor" strokeWidth="1.4" />
    </svg>
  );
}
