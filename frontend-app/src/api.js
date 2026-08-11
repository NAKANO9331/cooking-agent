// API 封装（匿名模式：无需 token）
const BASE = '';

async function api(path, body, method = 'POST') {
  const headers = { 'Content-Type': 'application/json' };
  const res = await fetch(BASE + path, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || data.message || '请求失败');
  return data;
}

export const recommend = (text) => api('/api/recommend', { text, top_n: 3 });
export const getFridge = () => api('/api/fridge', null, 'GET');
export const removeFridgeItem = (name) => api('/api/fridge/items', { name }, 'DELETE');
export const clearFridge = () => api('/api/fridge', null, 'DELETE');
export const generateShoppingList = (recipes) => api('/api/shopping-list/generate', { recipes });
export const specify = (dish) => api('/api/specify', { dish });
export const consume = (recipeId) => api('/api/fridge/consume', { recipe_id: recipeId });
export const undo = () => api('/api/undo', {});
export const getHistory = () => api('/api/history', null, 'GET');
export const getAuthStatus = () => api('/api/auth/status', null, 'GET');
export { api };
