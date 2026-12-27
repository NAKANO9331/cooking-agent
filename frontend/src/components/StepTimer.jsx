// 步驟計時器：開始／暫停／重置；時間到時聲音＋震動＋畫面同時提示（不用會擋住畫面的 alert）
import { useEffect, useState } from 'react';
import { AlarmClock, Pause, Play } from 'lucide-react';
import { haptic } from '../motion';

function beep() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.frequency.value = 880;
    gain.gain.value = 0.3;
    osc.start();
    setTimeout(() => { osc.stop(); ctx.close(); }, 600);
  } catch (e) { /* 音效失敗靜默 */ }
}

const fmt = (secs) => `${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, '0')}`;

export default function StepTimer({ initialSeconds = 120 }) {
  const [secondsLeft, setSecondsLeft] = useState(initialSeconds);
  const [isRunning, setIsRunning] = useState(false);

  useEffect(() => {
    setSecondsLeft(initialSeconds);
    setIsRunning(false);
  }, [initialSeconds]);

  useEffect(() => {
    if (!isRunning) return undefined;
    if (secondsLeft === 0) {
      setIsRunning(false);
      // 三種回饋在同一刻發生，才知道是「計時結束」造成的
      beep();
      haptic([200, 100, 200]);
      return undefined;
    }
    const t = setTimeout(() => setSecondsLeft(s => s - 1), 1000);
    return () => clearTimeout(t);
  }, [isRunning, secondsLeft]);

  const finished = secondsLeft === 0;
  const progress = 1 - secondsLeft / initialSeconds;

  return (
    <div className="mt-6 flex items-center justify-center gap-3" role="timer" aria-live={finished ? 'assertive' : 'off'}>
      <button
        onClick={() => (finished ? setSecondsLeft(initialSeconds) : setIsRunning(!isRunning))}
        className={`relative h-12 pl-4 pr-5 rounded-full text-sm font-semibold flex items-center gap-3 overflow-hidden ${
          finished ? 'bg-amber-500/20 text-amber-300'
            : isRunning ? 'bg-emerald-500/15 text-emerald-300' : 'bg-slate-800 text-slate-200 hover:bg-slate-700'}`}
      >
        {/* 進度條在按鈕底部，持續顯示狀態 */}
        <span className="absolute left-0 bottom-0 h-0.5 bg-emerald-400/70" style={{ width: `${progress * 100}%`, transition: 'width 1s linear' }} />
        {finished ? <AlarmClock className="size-5" strokeWidth={1.75} /> : <span className="font-mono text-lg">{fmt(secondsLeft)}</span>}
        <span className="inline-flex items-center gap-1.5">
          {finished ? '時間到！再計一次'
            : isRunning ? <><Pause className="size-4" strokeWidth={2} />暫停</>
              : <><Play className="size-4" strokeWidth={2} />開始計時</>}
        </span>
      </button>
      {!finished && secondsLeft !== initialSeconds && (
        <button onClick={() => { setIsRunning(false); setSecondsLeft(initialSeconds); }}
          className="h-12 px-3 rounded-full text-sm text-slate-400 hover:text-slate-200">重置</button>
      )}
    </div>
  );
}
