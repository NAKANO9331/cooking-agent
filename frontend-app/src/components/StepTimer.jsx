// 动态倒计时组件（bug3 修复）：开始/暂停/重置 + 结束提醒
import { useEffect, useState } from 'react';

export default function StepTimer({ initialSeconds = 120 }) {
  const [secondsLeft, setSecondsLeft] = useState(initialSeconds);
  const [isRunning, setIsRunning] = useState(false);

  // 切换步骤时重置倒计时
  useEffect(() => {
    setSecondsLeft(initialSeconds);
    setIsRunning(false);
  }, [initialSeconds]);

  // 倒计时核心引擎
  useEffect(() => {
    let timer = null;
    if (isRunning && secondsLeft > 0) {
      timer = setInterval(() => {
        setSecondsLeft(prev => prev - 1);
      }, 1000);
    } else if (secondsLeft === 0 && isRunning) {
      setIsRunning(false);
      try {
        // 结束提示：蜂鸣 + 系统通知（有权限时）
        const ctx = new (window.AudioContext || window.webkitAudioContext)();
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.frequency.value = 880;
        gain.gain.value = 0.3;
        osc.start();
        setTimeout(() => { osc.stop(); ctx.close(); }, 600);
      } catch (e) { /* 音效失败静默 */ }
      alert('⏰ 倒计时结束！可以进行下一步啦～');
    }
    return () => { if (timer) clearInterval(timer); };
  }, [isRunning, secondsLeft]);

  const formatTime = (secs) => {
    const m = Math.floor(secs / 60);
    const s = secs % 60;
    return m > 0 ? `${m}分${s}秒` : `${s}秒`;
  };

  return (
    <div className="flex items-center justify-center gap-3 my-3">
      <button
        onClick={() => setIsRunning(!isRunning)}
        disabled={secondsLeft === 0}
        className={`px-4 py-2 rounded-xl text-xs font-bold transition flex items-center gap-2 disabled:opacity-40 ${
          isRunning
            ? 'bg-amber-500/20 text-amber-400 border border-amber-500/30'
            : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30 hover:bg-emerald-500/30'
        }`}
      >
        <span>⏱ {formatTime(secondsLeft)}</span>
        <span>{isRunning ? '⏸ 暂停' : secondsLeft === 0 ? '已结束' : '▶ 开始计时'}</span>
      </button>
      {secondsLeft !== initialSeconds && (
        <button
          onClick={() => { setIsRunning(false); setSecondsLeft(initialSeconds); }}
          className="text-xs text-slate-500 hover:text-slate-300 underline"
        >
          重置
        </button>
      )}
    </div>
  );
}
