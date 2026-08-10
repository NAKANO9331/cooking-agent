# 冰箱消库存 · 智能烹饪管家 Agent（MVP 阶段①）

多用户的做饭 Agent：**输入现有食材 → 推荐 2-3 道菜 + 缺失食材标注 + 精确量化**（"少许/适量"全部转成克数/匙数）。对应需求文档 `C:\Users\zzy\Desktop\agent\first\1.txt / 2.txt`。

## 架构

```
用户输入(文字) ──> LLM 输入解析 ──> 规则匹配引擎 ──> 结构化输出(2.txt Schema)
                     (自由文本→JSON)  (结构化菜谱库)   (summary + matched_recipes)
                                            │
                                     app/nutrition.py
                                (中国食物成分表数据, 110+食材)
```

**设计原则**：菜谱匹配与量化全部走**规则引擎 + 结构化菜谱库**（可靠、可解释、无幻觉），LLM 只做两件事：①解析自由文本输入 ②（可选）润色文案。

## 目录结构

```
cooking-agent/
├── app/
│   ├── main.py        # FastAPI（多用户 + 推荐 + 菜谱 + 营养）
│   ├── engine.py      # 两段式推荐引擎
│   ├── prompts.py     # 输入解析 Prompt + 输出组装
│   ├── recipes.py     # 结构化菜谱库 + 匹配引擎
│   ├── nutrition.py   # 营养查询/估算（成分表）
│   └── auth.py        # 多用户注册/登录（SQLite + PBKDF2）
├── data/
│   ├── recipes/       # 结构化菜谱 JSON（recipe_XXX.json + SCHEMA.md）
│   └── nutrition/     # food_nutrition.json（成分表数据）
├── frontend/
│   └── index.html     # 极简前端（登录 + 推荐卡片）
├── scripts/
│   └── test_core.py   # 核心自测
├── requirements.txt
└── .env               # 从 .env.example 复制填 key
```

## 快速开始

```bash
cd cooking-agent
python -m venv .venv
.venv\Scripts\activate          # Windows；Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # 填 CHAT_API_KEY
uvicorn app.main:app --port 8000 --reload
```

打开 http://localhost:8000 ，注册 → 描述冰箱食材 → 拿推荐。

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | /api/auth/register | 注册 {username, password} |
| POST | /api/auth/login | 登录 → {token} |
| GET | /api/auth/me | 当前用户（Bearer） |
| POST | /api/recommend | 消库存推荐 {text, top_n?}（需登录） |
| GET | /api/recipes | 菜谱库列表 |
| GET | /api/nutrition?name= | 食材营养查询 |

## 数据现状与下一步

- **菜谱库**：4 道结构化菜谱（番茄炒鸡蛋/肉沫焖豆腐/黄瓜炒鸡蛋/紫菜蛋花汤）。下一步：扩充到 100 道（`scripts/build_recipes.py` 从《四季家常菜》Markdown 半自动提取 + 人工校验）
- **营养库**：110+ 常见食材（《中国食物成分表》风格，每 100g 能量/蛋白/脂肪/碳水）。可继续扩充
- **MVP 后续（阶段②）**：冰箱库存持久化（已有 user_profiles 表）、购物清单导出、拍照识食材

## 测试

```bash
python scripts/test_core.py    # 核心逻辑自测（无需 key）
```
