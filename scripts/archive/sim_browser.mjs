// 用 Node fetch 模拟浏览器行为（含 setItem 语义）
const BASE = 'http://127.0.0.1:8000';

async function api(path, body, method = 'POST', token) {
  const headers = { 'Content-Type': 'application/json' };
  if (token) headers['Authorization'] = 'Bearer ' + token;
  const res = await fetch(BASE + path, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  console.log(`  [${method}] ${path} -> ${res.status}`, JSON.stringify(data).slice(0, 120));
  if (!res.ok) throw new Error(data.detail || data.message || '请求失败');
  return data;
}

(async () => {
  console.log('=== 模拟用户：注册 ===');
  const username = 'node_user_' + Date.now().toString(36);
  const r = await api('/api/auth/register', { username, password: 'testpass123' });
  let token = r.token;
  console.log('  r.token =', token ? token.slice(0, 10) + '...' : 'UNDEFINED!!');

  console.log('=== 模拟：进入主界面加载冰箱 ===');
  try {
    await api('/api/fridge', null, 'GET', token);
  } catch (e) { console.log('  冰箱加载失败:', e.message); }

  console.log('=== 模拟：推荐 ===');
  try {
    await api('/api/recommend', { text: '冰箱里有2个鸡蛋' }, 'POST', token);
  } catch (e) { console.log('  推荐失败:', e.message); }
})();
