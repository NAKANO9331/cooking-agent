// 手繪風插圖：Logo（戴廚師帽的貓，只有外輪廓）、主角貓（麥克筆塗鴉風、有待機動畫）、食材小圖、入口圖示
// 線條用 --line（咖啡色，不用黑色），筆畫刻意斷開、底色稍微錯位，做出手繪感；動畫樣式在 index.css（.cat-*）
import { useId } from 'react';
import { LOGO_DOTS, LOGO_STROKES, LOGO_VIEWBOX } from '../logoPaths';

const LINE = 'var(--line)';
const CAT = 'var(--cat-light)';
const CAT_DARK = 'var(--cat)';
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

// ---------- Logo：戴廚師帽的貓臉（手繪稿描的線條，跟著文字顏色） ----------
// weight：小尺寸顯示時把線加粗，才不會糊掉
export function CatLogo({ className = 'size-9', title = '選單', weight = 1.5 }) {
  return (
    <svg viewBox={LOGO_VIEWBOX} className={className} fill="none" stroke="currentColor"
      strokeLinecap="round" strokeLinejoin="round" role="img" aria-label={title}>
      {LOGO_STROKES.map(({ d, w }) => <path key={d} d={d} strokeWidth={w * weight} />)}
      {LOGO_DOTS.map(({ cx, cy, r }) => <circle key={cx} cx={cx} cy={cy} r={r * Math.min(weight, 1.6)} fill="currentColor" stroke="none" />)}
    </svg>
  );
}

// ---------- 食材小圖（麥克筆線條、底色錯位） ----------
const label = { fontFamily: 'var(--font-hand)', fontSize: 12, fill: LINE, stroke: 'none', letterSpacing: 1 };
const off = 'translate(2.5 2.5)';   // 底色和線條稍微錯開，像手工上色

function Egg() {
  return (
    <g>
      <path transform={off} d="M-20 0 C-22 -14 -6 -20 4 -16 C16 -21 25 -8 20 2 C24 14 6 20 -4 16 C-16 20 -23 10 -20 0 Z" fill="#fff6e0" stroke="none" />
      <circle transform={off} cx="0" cy="0" r="8" fill="#f6c453" stroke="none" />
      <path d="M-20 2 C-23 -12 -8 -20 4 -16 C14 -20 25 -9 20 2" />
      <path d="M18 8 C12 17 -2 19 -10 16" />
      <path d="M-7 -3 A8 8 0 1 1 -5 5" />
      <path d="M-3 -4 q 2 -2 4 -1" strokeWidth="2" />
    </g>
  );
}

function RiceBowl() {
  return (
    <g>
      <path className="steam" style={{ animationDelay: '0s' }} d="M-7 -16 q -4 -5 0 -10 q 4 -5 0 -10" strokeWidth="2.4" />
      <path className="steam" style={{ animationDelay: '0.8s' }} d="M3 -16 q -4 -5 0 -10 q 4 -5 0 -10" strokeWidth="2.4" />
      <path transform={off} d="M-23 -3 L23 -3 C21 13 11 19 0 19 C-11 19 -21 13 -23 -3 Z" fill="#fdf0dc" stroke="none" />
      <path d="M4 -10 L24 -28 M9 -8 L28 -24" />
      <path d="M-18 -4 q 4 -7 8 -2 q 4 -7 8 -2 q 4 -7 8 -2 q 4 -7 8 -2" strokeWidth="2.4" />
      <path d="M-24 -3 L22 -3" />
      <path d="M-22 1 C-20 13 -10 19 0 19 C10 19 19 13 21 2" />
      <path d="M-6 20 l 1 4 l 10 0 l 1 -4" />
    </g>
  );
}

function Tomato() {
  return (
    <g>
      <path transform={off} d="M0 -14 C14 -15 19 -3 17 6 C15 15 7 19 0 19 C-7 19 -15 15 -17 6 C-19 -3 -14 -15 0 -14 Z" fill="#f1a08c" stroke="none" />
      <path d="M-13 -7 C-20 5 -12 19 0 19 C12 19 19 8 16 -4 C14 -10 10 -13 6 -14" />
      <path d="M-9 -12 L-2 -9 L0 -16 L3 -9 L9 -12" strokeWidth="2.6" />
      <path d="M0 -16 L1 -22" />
      <path d="M-9 4 q -1 -5 3 -8" strokeWidth="2.2" stroke={CREAM} />
    </g>
  );
}

function Fish() {
  return (
    <g>
      <path transform={off} d="M-24 0 C-14 -14 10 -14 17 0 C10 14 -14 14 -24 0 Z M16 0 L28 -10 L26 9 Z" fill="#c9dcdf" stroke="none" />
      <path d="M-24 0 C-14 -13 6 -14 16 -2 L28 -10 L26 9 L16 3" />
      <path d="M-21 4 C-12 12 4 13 12 6" />
      <circle cx="-14" cy="-2" r="2.2" fill={LINE} stroke="none" />
      <path d="M-4 -4 l 3 3 l -3 3 M3 -4 l 3 3 l -3 3" strokeWidth="2" />
    </g>
  );
}

function Carrot() {
  return (
    <g>
      <path transform={off} d="M-8 -12 L8 -12 C8 4 3 16 0 22 C-3 16 -8 4 -8 -12 Z" fill="#f6b77a" stroke="none" />
      <path d="M-3 -13 C-8 -22 -12 -20 -11 -26 M1 -13 C1 -24 4 -26 2 -30 M4 -13 C10 -21 15 -19 13 -25" stroke="#7d9a52" />
      <path d="M-9 -12 L9 -12" />
      <path d="M-8 -11 C-7 4 -3 14 0 21" />
      <path d="M8 -11 C7 2 4 11 2 16" />
      <path d="M-5 -3 l 5 0 M2 5 l 4 0" strokeWidth="2" />
    </g>
  );
}

function Mushroom() {
  return (
    <g>
      <path transform={off} d="M-20 2 C-20 -18 20 -18 20 2 Z" fill="#d9a07a" stroke="none" />
      <path transform={off} d="M-7 4 L-5 18 L6 18 L7 4 Z" fill="#fff6e0" stroke="none" />
      <path d="M-20 2 C-21 -16 14 -20 19 -2" />
      <path d="M-17 3 L18 3" />
      <path d="M-7 5 C-8 10 -7 15 -5 18 L6 18 C7 14 7 9 6 5" />
      <circle cx="-8" cy="-6" r="2.4" strokeWidth="2" />
      <circle cx="5" cy="-9" r="1.8" strokeWidth="2" />
    </g>
  );
}

function Broccoli() {
  return (
    <g>
      <path transform={off} d="M-17 2 C-25 0 -23 -15 -12 -12 C-12 -23 5 -25 7 -14 C15 -21 25 -10 17 -1 C19 6 -15 8 -17 2 Z" fill="#a9c27e" stroke="none" />
      <path transform={off} d="M-6 3 L-4 19 L5 19 L7 3 Z" fill="#fff6e0" stroke="none" />
      <path d="M-17 2 C-25 0 -23 -15 -12 -12 C-12 -23 5 -25 7 -14 C15 -21 25 -10 16 -1" />
      <path d="M-6 3 C-5 9 -5 14 -4 19 L5 19 C5 14 6 9 7 3" />
      <path d="M-8 -5 q 3 -3 6 0 M3 -8 q 3 -3 6 0" strokeWidth="2" />
    </g>
  );
}

// 食材圍成一圈（上下兩段圓弧）繞著貓：以貓為中心的橢圓，角度避開左右兩側的貓身
const RING = { cx: 745, cy: 400, rx: 640, ryTop: 560, ryBottom: 470 };
const at = (deg) => {
  const r = (deg * Math.PI) / 180;
  return { x: Math.round(RING.cx + RING.rx * Math.cos(r)), y: Math.round(RING.cy + (deg > 180 ? RING.ryTop : RING.ryBottom) * Math.sin(r)) };
};
const FOODS = [
  { C: Egg, ...at(200), text: 'EGG', delay: '0s' },
  { C: RiceBowl, ...at(238), text: 'RICE', delay: '0.6s' },
  { C: Fish, ...at(302), text: 'FISH', delay: '1.8s' },
  { C: Tomato, ...at(340), text: 'TOMATO', delay: '1.2s' },
  { C: Carrot, ...at(48), text: 'CARROT', delay: '1.5s' },
  { C: Mushroom, ...at(90), text: 'MUSHROOM', delay: '0.3s' },
  { C: Broccoli, ...at(132), text: 'BROCCOLI', delay: '0.9s' },
];

// ---------- 主角貓：趴著的麥克筆塗鴉貓，戴高帽子，旁邊有驚嘆號和速度線 ----------
function SketchCat() {
  return (
    <g>
      {/* 速度線（一閃一閃） */}
      <path className="cat-part cat-dash" d="M360 585 L410 562 M365 605 L432 578 M370 625 L450 592 M378 642 L480 600" strokeWidth="11" />
      {/* 驚嘆號（偶爾跳一下） */}
      <g className="cat-part cat-alert">
        <path d="M335 180 C320 210 330 290 365 320 C385 300 382 230 360 180 C352 165 340 168 335 180 Z" fill={CREAM} />
        <path d="M370 352 a 12 14 0 1 1 1 0" fill={CREAM} />
      </g>

      <g className="cat-part body-act">
      <g className="cat-part cat-breathe">
        {/* 尾巴 */}
        <g className="cat-part cat-tail">
          <path d="M1050 400 C1078 330 1100 265 1125 228 C1145 205 1182 215 1172 245 C1158 300 1122 360 1092 412 Z" fill={CAT} stroke="none" />
          <path d="M1055 395 C1080 330 1100 265 1125 228 C1145 205 1182 215 1172 245 C1158 300 1122 360 1090 410" />
          <path d="M1112 300 l 26 10 M1130 262 l 24 8" stroke={CAT_DARK} strokeWidth="10" />
        </g>
        {/* 身體底色（線條故意斷開，露出底色邊緣） */}
        <path d="M468 330 L492 278 L522 325 L560 325 L775 312 L782 302 L822 266 L842 325 L890 340 C1010 345 1080 410 1100 470 C1112 530 1082 568 1055 578 L880 525 L826 520 C826 532 822 540 815 548 C800 560 780 552 782 528 L745 536 L540 548 C500 553 452 556 444 538 C436 518 470 500 505 492 L470 470 C440 450 440 415 462 398 Z" fill={CAT} stroke="none" />
        {/* 背上的虎斑 */}
        <path d="M915 372 q 12 18 2 36 M965 388 q 12 18 2 36 M1015 414 q 10 16 2 32" stroke={CAT_DARK} strokeWidth="12" />
        {/* 輪廓 */}
        <path d="M468 330 L492 278 L522 325" />
        <path d="M555 325 L775 311" />
        <path d="M890 340 C1010 345 1080 410 1100 470 C1112 530 1082 568 1055 578" />
        <path d="M880 525 C950 530 1010 545 1052 556" />
        <path d="M540 548 C600 540 680 538 745 536" />
        <path d="M505 492 C470 500 436 518 444 538 C452 556 500 553 538 548" />
        <path d="M462 548 l 5 -12 M478 551 l 4 -12" strokeWidth="8" />
        <path d="M782 528 C780 552 800 560 815 548 C822 540 826 532 826 520" />
        <path d="M462 398 C440 415 440 450 470 470" />
        {/* 右耳（偶爾抖一下） */}
        <path className="cat-part cat-ear" d="M782 302 L822 266 L842 325" />
        {/* 臉：腮紅、眼睛（會眨眼）、ω 嘴、鬍鬚 */}
        <ellipse cx="520" cy="430" rx="24" ry="12" fill="#f2a0a0" opacity="0.45" stroke="none" />
        <ellipse cx="775" cy="420" rx="24" ry="12" fill="#f2a0a0" opacity="0.45" stroke="none" />
        <g className="eyes-dot">
          <g className="cat-part cat-blink">
            <circle cx="545" cy="380" r="11" fill={LINE} stroke="none" />
            <circle cx="750" cy="370" r="11" fill={LINE} stroke="none" />
          </g>
        </g>
        <path className="eyes-happy" d="M526 388 q 19 -26 38 0 M731 378 q 19 -26 38 0" strokeWidth="10" />
        <path d="M598 416 C592 442 618 448 638 426 C648 446 682 442 682 414" />
        <path d="M380 410 l 30 2 M385 442 l 28 2 M818 386 l 55 0 M814 426 l 50 3" strokeWidth="11" />

        {/* 高帽子（輕輕晃） */}
        <g className="cat-part hat-act">
        <g className="cat-part cat-hat">
          <path d="M575 120 C538 92 560 44 700 40 C802 40 832 92 790 126 L760 160 L758 300 L585 305 Z" fill={CREAM} stroke="none" />
          <path d="M558 108 C530 64 640 38 720 40 C792 42 820 70 812 100 C802 126 772 133 736 136" />
          <path d="M790 80 q 9 10 1 22" strokeWidth="10" />
          <path d="M576 118 C579 180 581 240 586 302" />
          <path d="M760 160 C760 210 758 250 758 290" />
          <path d="M600 246 L742 246" />
          <path d="M605 300 L620 262 M625 300 L642 262 M645 300 L662 262 M665 300 L682 262 M685 300 L702 262 M705 300 L722 262 M725 302 L738 270" strokeWidth="9" />
          <path d="M660 110 l 2 10 M680 112 l 2 10 M700 114 l 3 10 M618 185 l 2 22 M658 182 l 2 22 M700 180 l -4 22" strokeWidth="9" />
        </g>
        </g>
      </g>
      </g>
    </g>
  );
}

// 首頁主插圖：塗鴉貓 + 四周的食材小圖
// action：點貓時隨機的動作 hop（跳一下、帽子飛起）／wiggle（開心扭一扭、尾巴猛搖）／hat（帽子轉一圈、驚嘆號跳）
export function CatScene({ className = '', action = null, actionKey = 0 }) {
  const fid = `wobble-${useId().replace(/:/g, '')}`;
  return (
    <svg viewBox="50 -230 1390 1290" className={className} role="img" aria-label="戴高帽子的貓趴著，周圍一圈有雞蛋、米飯、魚、番茄、紅蘿蔔、香菇和花椰菜">
      <defs><Wobble id={fid} scale={6} /></defs>
      <g filter={`url(#${fid})`} stroke={LINE} strokeWidth="13" strokeLinecap="round" strokeLinejoin="round" fill="none">
        {FOODS.map(({ C, x, y, text, delay }) => (
          <g key={text} transform={`translate(${x} ${y}) scale(3.9)`} strokeWidth="3.2">
            <g className="cat-part doodle-float" style={{ animationDelay: delay, transformOrigin: 'center' }}>
              <C />
              <text x="0" y="36" textAnchor="middle" style={label}>{text}</text>
            </g>
          </g>
        ))}
        <ellipse cx="800" cy="600" rx="300" ry="16" fill={LINE} opacity="0.08" stroke="none" />
        <g key={actionKey} className={action ? `act-${action}` : ''}>
          <SketchCat />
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
