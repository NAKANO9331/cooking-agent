// 邀請碼畫面：公開分享做使用者測試時，沒有透過分享連結（?code=）進來的人在這裡輸入
import { useState } from 'react';
import { ChefHat } from 'lucide-react';
import { setAccessCode } from '../access';

export default function AccessGate({ onPass }) {
  const [code, setCode] = useState('');
  const [error, setError] = useState('');
  const [checking, setChecking] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    const value = code.trim().toUpperCase();
    if (!value) { setError('請輸入邀請碼'); return; }
    setChecking(true);
    setError('');
    try {
      const res = await fetch('/api/access', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ code: value }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data.ok) {
        setAccessCode(value);
        onPass();
      } else {
        setError(data.detail || '邀請碼不正確，請再確認一次');
      }
    } catch (err) {
      setError('連不上伺服器，請稍後再試');
    } finally {
      setChecking(false);
    }
  };

  return (
    <div className="min-h-dvh bg-slate-950 grid place-items-center p-4">
      <form onSubmit={submit} className="rise-in material rounded-3xl w-full max-w-sm p-6 text-center">
        <div className="mx-auto mb-4 size-14 rounded-full bg-emerald-500/10 text-emerald-400 grid place-items-center">
          <ChefHat className="size-7" strokeWidth={1.5} />
        </div>
        <h1 className="text-xl font-bold text-slate-100">冰箱清庫存 使用者測試</h1>
        <p className="text-sm text-slate-400 mt-1.5">請輸入測試人員提供的邀請碼</p>
        <input
          value={code}
          onChange={e => { setCode(e.target.value); setError(''); }}
          autoFocus
          autoCapitalize="characters"
          autoComplete="off"
          spellCheck={false}
          aria-label="邀請碼"
          aria-invalid={!!error}
          aria-describedby="gate-error"
          placeholder="例：P01-K7M2Q"
          className="mt-5 w-full h-12 bg-slate-950/60 rounded-2xl px-4 text-center text-lg tracking-[0.3em] font-mono uppercase text-slate-100 placeholder-slate-500 placeholder:tracking-normal border border-slate-700/60 focus:outline-none focus:border-emerald-500/60"
        />
        <p id="gate-error" role="alert" className="min-h-5 mt-2 text-xs text-red-400">{error}</p>
        <button type="submit" disabled={checking}
          className="mt-1 w-full h-12 bg-emerald-500 hover:brightness-110 disabled:opacity-50 text-on-accent font-semibold rounded-2xl">
          {checking ? '確認中…' : '開始使用'}
        </button>
      </form>
    </div>
  );
}
