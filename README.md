# 🍳 智能烹饪管家（Smart Cooking Agent）

> 家庭智能美食与健康管家：**消库存推荐 → 冰箱智能管理 → 备菜流水线 → 做菜陪伴 → 伙食账本** 的一站式 Agent。

基于 FastAPI + React + LangGraph + ChromaDB 构建，支持拍照识食材、环境感知（时间/天气/位置）、自我反思推荐、成本精算与一键撤销。

---

## ✨ 功能全景

### 阶段一：MVP 闭环（✅ 已完成）
- **消库存推荐**：输入/拍照食材 → 智能推荐 2-3 道菜，优先「可直接做」的菜，缺料自动标注并提供**替代方案**
- **冰箱智能管理**：14 天保鲜（按食材类型差异化：鸡肉 2 天 / 鸡蛋 21 天 / 土豆 21 天…），临期 ≤3 天自动提醒
- **购物清单**：多菜合并去重、菜市动线分类（🥬🥩🧂🍚🍎）、Markdown 导出、历史记录
- **数据清洗管道**：乱码过滤、单位规范化（千克→克、一一把→把）

### 阶段二：LangGraph + RAG + MCP（✅ 已完成）
- **LangGraph 状态机**：`Guardrail → 环境注入 → RAG检索 → 规则引擎 → 自我反思 → 输出`，MemorySaver Checkpointer
- **自我反思节点**：口味重复 / 灶台冲突 / 营养失衡 → 自动换菜（三查三换）
- **RAG 知识库**：769 道菜谱 + 56 条代换字典 + 228 条厨艺知识，本地 bge-small-zh 中文向量检索（零 API 成本）
- **MCP 环境感知**：时间/季节/时段/天气静默注入，工作日午间自动倾向快手菜
- **备菜流水线**：洗切 → 腌制/泡发 → 调汁 → 开火，勾选式备菜清单 + 多菜同烹 Master Timeline

### 阶段三：多模态与生态（✅ 已完成 3.1 / 3.3 / 3.4）
- **拍照识食材**（3.1）：GLM-4V 视觉识别 → 单位自动换算 → 微调确认入库
- **HITL + Undo**（3.3）：做菜完成二次确认扣减，一键撤销恢复库存快照
- **伙食账本**（3.4）：265 种食材菜市均价，每道菜/人均成本精算 + 周开支统计

### 优化 1.0（✅ 已完成）
- 膳食平衡分（1-100）、翻车救场公式库（19 类）、口感平衡矩阵、季节价格平替、烹饪成就战报（对比外卖省钱）、保鲜衰减权重

---

## 🚀 快速开始

### 环境要求
- Python 3.11+ / Node.js 18+ / npm
- 首次运行会下载中文向量模型（bge-small-zh，约 95MB，走 hf-mirror 镜像）

### 1. 安装后端
```bash
cd cooking-agent
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # macOS/Linux
pip install -r requirements.txt
```

### 2. 配置环境变量
```bash
cp .env.example .env
```
编辑 `.env`：
| 变量 | 说明 | 必填 |
|---|---|---|
| `CHAT_API_KEY` | DeepSeek 对话 API Key（推荐引擎/输入解析） | ✅ |
| `CHAT_BASE_URL` | 默认 `https://api.deepseek.com/v1` | 可选 |
| `CHAT_MODEL` | 默认 `deepseek-chat` | 可选 |
| `VISION_API_KEY` | 智谱 GLM-4V Key（拍照识食材） | 拍照功能需要 |
| `VISION_BASE_URL` | 默认 `https://open.bigmodel.cn/api/paas/v4` | 可选 |
| `VISION_MODEL` | 默认 `glm-4v-flash` | 可选 |
| `AUTH_DISABLED` | `1`=匿名访客模式（默认）| 可选 |
| `WEATHER_CITY` | 默认城市（定位被拒时兜底，如 `北京`）| 可选 |

> 🔒 密钥只存本地 `.env`，已加入 `.gitignore`，不会上传。

### 3. 构建前端
```bash
cd frontend-app
npm install
npm run build        # 生产构建（dist 由 FastAPI 托管）
# 开发模式：npm run dev（http://localhost:5173，/api 自动代理）
```

### 4. 启动服务
```bash
cd ..
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
浏览器打开 **http://127.0.0.1:8000** 🎉

### 5. 初始化向量索引（首次）
```bash
.venv\Scripts\python.exe -c "import sys; sys.path.insert(0,'.'); from app.rag import build_index; print(build_index())"
```

---

## 📖 使用指南

### 场景一：消库存推荐
1. 在输入框打字描述，或**直接点「一键智能生成推荐菜谱」**（自动用冰箱库存）
2. 推荐结果按「✅ 可直接做」优先排序；缺料的菜显示「🛒 补 N 样就能做」+ 替代方案（如腐竹可换千张）
3. 顶部智能提示：临期食材提醒 / 自动优化搭配 / 口感平衡 / 季节平替

### 场景二：拍照识冰箱
1. 点冰箱卡片右上角「📷 拍照识食材」
2. 拍冰箱内部或一堆食材 → 自动识别种类/数量 → 微调 → 「✅ 确认入库」
3. 直接再点推荐，就是真实库存的消库存推荐

### 场景三：指定点菜
- 切「🎯 指定点菜」Tab，输入想吃的菜（如"鱼香肉丝"）→ 查缺补漏 + 一键生成购物清单

### 场景四：做菜全流程
1. 推荐卡片点「开始做这道菜」→ 专注模式（超大字号分步）
2. 步骤含计时 → 点「▶ 开始计时」（到点蜂鸣提醒）；不会的刀工 → 「🔪 查厨艺知识」
3. 勾选 2 道菜 → 备菜流水线（洗切/腌制/调汁）+ Master Timeline
4. 完成 → 确认扣减库存 → 误点可「↩️ 撤销」→ 查看烹饪战报（省了多少钱/时间）

### 场景五：省钱精算
- 勾选菜品 → 伙食账本：本餐合计 / 人均 / 控成本建议 / 周采购统计
- 做菜翻车 → 「🚨 翻车救场」输入症状（咸了/太辣/汤太稀）→ 补救公式

---

## 🗂 目录结构
```
cooking-agent/
├── app/                    # 后端核心
│   ├── main.py             # FastAPI 入口（全部 API）
│   ├── graph.py            # LangGraph 状态机（Guardrail→环境→RAG→规则→反思→输出）
│   ├── recipes.py          # 规则匹配引擎（769 道菜谱）
│   ├── nutrition.py        # 营养估算（687 种食材 + 2383 别名）
│   ├── rag.py              # ChromaDB 向量检索（bge-small-zh 本地）
│   ├── envtools.py         # MCP 环境工具（时间/季节/天气/位置）
│   ├── vision.py           # 拍照识食材（GLM-4V）
│   ├── cost.py             # 伙食账本（265 种均价）
│   ├── optimize.py         # 优化引擎（膳食分/救场/口感/季节/战报/保鲜权重）
│   ├── history.py          # 操作日志与 Undo
│   ├── fridge.py           # 冰箱库存（14 天差异化保鲜）
│   ├── shopping.py         # 购物清单
│   └── prep.py             # 备菜流水线 + Master Timeline
├── frontend-app/           # React + Tailwind 前端
│   └── src/components/     # EnvBar/RecipeCard/PrepPanel/CostPanel/RescueTool/StepTimer...
├── data/                   # 数据资产
│   ├── recipes/            # 769 道结构化菜谱 JSON
│   ├── nutrition/          # 营养表（food_nutrition.json）
│   ├── kitchen_knowledge/  # 228 条厨艺知识
│   ├── prices.json         # 菜市均价表（可自定义）
│   ├── shelf_life.json     # 食材保鲜期表（FDA 来源）
│   └── substitutions.json  # 代换字典
├── scripts/                # 工具脚本（OCR/结构化/营养扩充/测试）
└── requirements.txt
```

## 📡 API 概览
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/recommend` | 消库存推荐（LangGraph 全链路）|
| POST | `/api/specify` | 指定点菜查缺补漏 |
| GET/POST/DELETE | `/api/fridge*` | 冰箱 CRUD / 扣减 / 撤销 |
| POST | `/api/undo` | 一键撤销上一步 |
| POST | `/api/vision/ingredients` | 拍照识别食材 |
| POST | `/api/prep-checklist` | 备菜流水线 |
| POST | `/api/cost/menu` | 菜单成本精算 |
| GET | `/api/rescue` | 翻车救场 |
| GET | `/api/env/context` | 环境上下文（时间/天气）|
| GET | `/api/rag/search` | 语义检索 |
| GET | `/api/substitutions` | 食材代换 |
| GET | `/api/knowledge/search` | 厨艺知识查询 |
| GET | `/api/prices` | 菜市均价表 |
| GET | `/api/budget/weekly` | 周开支统计 |

## 🛠 技术栈
- **后端**：FastAPI · SQLite · LangGraph · ChromaDB · fastembed(bge-small-zh) · 智谱 GLM-4V
- **前端**：React 18 · Vite · Tailwind CSS 4（深色玻璃拟态）
- **数据**：769 道结构化菜谱（OCR+LLM 管线）· 687 种营养食材 · 265 种菜价 · FDA 保鲜期表

## 📜 数据来源声明
- 菜谱：OCR 自《一看就会四季家常菜一本全》系列 + LLM 结构化（原书文本未随仓库分发）
- 营养数据：中国食物成分表 / USDA / 中国疾控中心（表中标注来源）
- 保鲜期：FDA Cold Food Storage Chart / 明尼苏达卫生部 / 央广网
- 菜价：菜市参考均价（`data/prices.json` 可自行修改）

## 📝 License
仅供个人学习使用。菜谱内容版权归原出版社所有。
