"""消库存推荐 Agent - FastAPI 入口（多用户）

接口：
- POST /api/auth/register  注册 {username, password}
- POST /api/auth/login     登录 → {token}
- GET  /api/auth/me        当前用户（Bearer token）
- POST /api/recommend      消库存推荐（需登录）{text, top_n?}
- GET  /api/recipes        菜谱库列表
- GET  /api/nutrition      营养查询 ?name=西红柿
- GET  /api/health
"""
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.auth import AUTH_DISABLED, ANONYMOUS_USER, get_user_by_token, init_db, login, register
from app.engine import recommend
from app.nutrition import lookup
from app.recipes import load_recipes

app = FastAPI(title="消库存推荐 Agent", version="0.1.0")
init_db()


class AuthRequest(BaseModel):
    username: str
    password: str


class RecommendRequest(BaseModel):
    text: str
    top_n: int = 3
    use_fridge: bool = True      # 推荐时叠加冰箱库存
    save_to_fridge: bool = True  # 推荐后把本次食材存回冰箱


class FridgeItemRequest(BaseModel):
    name: str
    amount: str = "1"
    unit: str = "g"


class FridgeRemoveRequest(BaseModel):
    name: str


def require_user(authorization: str | None = Header(default=None)) -> dict:
    """鉴权：匿名模式（AUTH_DISABLED=1）直接放行访客；否则校验 Bearer token"""
    if AUTH_DISABLED:
        return ANONYMOUS_USER
    import logging
    logging.getLogger("uvicorn").warning(f"[debug] require_user header={authorization!r}")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="请先登录")
    user = get_user_by_token(authorization[7:].strip())
    if user is None:
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")
    return user


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/auth/register")
def api_register(req: AuthRequest):
    return register(req.username, req.password)


@app.post("/api/auth/login")
def api_login(req: AuthRequest):
    return login(req.username, req.password)


@app.get("/api/auth/status")
def api_auth_status():
    """前端检测：当前是否要求登录"""
    return {"auth_required": not AUTH_DISABLED}


@app.get("/api/auth/me")
def api_me(user: dict = Depends(require_user)):
    return {"user_id": user["id"], "username": user["username"]}


@app.post("/api/recommend")
def api_recommend(req: RecommendRequest, authorization: str | None = Header(default=None)):
    user = require_user(authorization)
    try:
        # 第二阶段：LangGraph 状态机（Guardrail→环境→RAG→规则→反思→输出）
        from app.graph import run_graph
        return run_graph(req.text, user_id=user["id"], top_n=req.top_n,
                         mode="fridge", thread_id=f"r{user['id']}")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:  # noqa: BLE001
        # 状态机异常时回退旧引擎（可靠性兜底）
        from app.engine import recommend
        try:
            return recommend(req.text, top_n=req.top_n, user_id=user["id"],
                             use_fridge=req.use_fridge, save_to_fridge=req.save_to_fridge)
        except Exception as e2:
            raise HTTPException(status_code=503, detail=f"AI 服务异常: {e} / {e2}")


class SpecifyRequest(BaseModel):
    dish: str
    use_fridge: bool = True


@app.post("/api/specify")
def api_specify(req: SpecifyRequest, authorization: str | None = Header(default=None)):
    """指定点菜（查缺补漏）：点菜 → 对照冰箱算差额"""
    user = require_user(authorization)
    from app.engine import specify
    try:
        return specify(req.dish, user_id=user["id"], use_fridge=req.use_fridge)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class PrepRequest(BaseModel):
    recipes: list[dict]


@app.post("/api/prep-checklist")
def api_prep_checklist(req: PrepRequest):
    """备菜流水线：选中菜谱 → 洗切/腌制/调汁/开火 时间线 + Master Timeline"""
    from app.prep import build_master_timeline, build_prep_checklist
    checklist = build_prep_checklist(req.recipes)
    timeline = build_master_timeline(req.recipes)
    return {"checklist": checklist, "master_timeline": timeline}


@app.get("/api/env/context")
def api_env_context(lat: float | None = None, lon: float | None = None, city: str | None = None):
    """MCP 环境上下文（时间/天气/位置，前台展示用，支持经纬度）"""
    from app.envtools import build_env_context
    return build_env_context(city=city, lat=lat, lon=lon)


@app.get("/api/rag/search")
def api_rag_search(q: str = "", k: int = 5):
    """RAG 语义检索（菜谱/代换/知识）"""
    from app.rag import search
    if not q.strip():
        return {"results": []}
    return {"results": search(q.strip(), k=min(k, 10))}


@app.get("/api/substitutions")
def api_substitutions(name: str):
    """查食材代换方案"""
    from app.rag import get_substitution, search
    sub = get_substitution(name)
    if sub:
        return {"name": name, **sub}
    hits = search(f"没有{name} 用什么代替", k=1, type_filter="substitution")
    if hits:
        return {"name": name, "hint": hits[0]["content"]}
    raise HTTPException(status_code=404, detail=f"未找到「{name}」的代换方案")


class VisionRequest(BaseModel):
    image_base64: str


@app.post("/api/vision/ingredients")
def api_vision_ingredients(req: VisionRequest):
    """拍照/上传识别食材（3.1 视觉多模态）"""
    if len(req.image_base64) < 100:
        raise HTTPException(status_code=400, detail="图片数据无效")
    try:
        from app.vision import parse_fridge_image
        items = parse_fridge_image(req.image_base64)
        if not items:
            return {"items": [], "message": "没有识别到食材，试试拍清楚一点、光线好一点"}
        return {"items": items, "message": f"识别到 {len(items)} 种食材"}
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"视觉识别失败: {e}")


@app.get("/api/prices")
def api_prices():
    """食材均价表（元/斤）"""
    from app.cost import load_prices
    return {"prices": load_prices()}


@app.post("/api/cost/menu")
def api_cost_menu(req: PrepRequest):
    """菜单成本精算（3.4 伙食账本）"""
    from app.cost import menu_cost
    return menu_cost(req.recipes)


@app.get("/api/budget/weekly")
def api_budget_weekly(authorization: str | None = Header(default=None)):
    """周伙食开支统计"""
    user = require_user(authorization)
    from app.cost import weekly_budget
    return weekly_budget(user["id"])


# ---------- 优化 1.0：翻车救场 / 膳食分 / 口感平衡 / 季节平替 / 战报 ----------

@app.get("/api/rescue")
def api_rescue(problem: str = ""):
    """翻车救场：咸了/酸了/太辣... → 紧急补救公式"""
    from app.optimize import rescue_suggestion
    return {"results": rescue_suggestion(problem)}


class RecipesRequest(BaseModel):
    recipes: list[dict] = []


@app.post("/api/diet-score")
def api_diet_score(req: RecipesRequest):
    """膳食平衡分（1-100）"""
    from app.optimize import diet_score
    return {"scores": [{"title": r.get("title", ""), **diet_score(r)} for r in req.recipes]}


@app.post("/api/texture-balance")
def api_texture_balance(req: RecipesRequest):
    """菜单口感平衡（有干有湿有汤有菜）"""
    from app.optimize import texture_balance
    return texture_balance(req.recipes)


@app.post("/api/seasonal")
def api_seasonal(req: RecipesRequest):
    """季节价格平替建议"""
    from app.optimize import seasonal_suggestion
    all_ings = []
    for r in req.recipes:
        all_ings.extend(r.get("ingredients_used") or r.get("ingredients", []))
    return {"suggestions": seasonal_suggestion(all_ings)}


class RecipeIdRequest(BaseModel):
    recipe_id: str


@app.post("/api/cook-report")
def api_cook_report(req: RecipeIdRequest):
    """烹饪成就战报（做完菜后）"""
    from app.optimize import cook_report
    from app.recipes import get_recipe
    recipe = get_recipe(req.recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail=f"未找到菜谱: {req.recipe_id}")
    return cook_report(recipe, [], [])


@app.get("/api/fridge")
def api_fridge_get(authorization: str | None = Header(default=None)):
    """我的冰箱库存"""
    user = require_user(authorization)
    from app.fridge import get_fridge
    return {"items": get_fridge(user["id"])}


@app.post("/api/fridge/items")
def api_fridge_add(req: FridgeItemRequest, authorization: str | None = Header(default=None)):
    """添加/更新食材"""
    user = require_user(authorization)
    from app.fridge import add_item
    try:
        items = add_item(user["id"], req.name, req.amount, req.unit)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"items": items}


@app.delete("/api/fridge/items")
def api_fridge_remove(req: FridgeRemoveRequest, authorization: str | None = Header(default=None)):
    """删除食材"""
    user = require_user(authorization)
    from app.fridge import remove_item
    return {"items": remove_item(user["id"], req.name)}


@app.delete("/api/fridge")
def api_fridge_clear(authorization: str | None = Header(default=None)):
    """清空冰箱（HITL：前端确认 + 可撤销）"""
    user = require_user(authorization)
    from app.fridge import clear, get_fridge
    from app.history import log_operation
    before = get_fridge(user["id"])
    clear(user["id"])
    log_operation(user["id"], "clear", f"清空冰箱（{len(before)} 种食材）", before, [])
    return {"items": [], "undo": True}


class ConsumeRequest(BaseModel):
    recipe_id: str


@app.post("/api/fridge/consume")
def api_fridge_consume(req: ConsumeRequest, authorization: str | None = Header(default=None)):
    """做完菜扣减库存：按菜谱消耗主食材，扣完自动删除（HITL 确认 + 可撤销）"""
    user = require_user(authorization)
    from app.fridge import consume, get_fridge
    from app.history import log_operation
    from app.recipes import get_recipe
    recipe = get_recipe(req.recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail=f"未找到菜谱: {req.recipe_id}")
    before = get_fridge(user["id"])
    result = consume(user["id"], recipe)
    after = get_fridge(user["id"])
    log_operation(user["id"], "consume", f"做完「{recipe['title']}」扣减库存", before, after)
    result["undo"] = True
    return result


class UndoRequest(BaseModel):
    log_id: int | None = None


@app.post("/api/undo")
def api_undo(req: UndoRequest, authorization: str | None = Header(default=None)):
    """一键撤销上一步操作（恢复库存快照）"""
    user = require_user(authorization)
    from app.history import undo
    result = undo(user["id"], req.log_id)
    if result is None:
        return {"status": "empty", "message": "没有可撤销的操作"}
    result["status"] = "success"
    result["message"] = f"已撤销：{result['detail']}"
    return result


@app.get("/api/history")
def api_history(authorization: str | None = Header(default=None), limit: int = 10):
    """操作历史（支持指定撤销）"""
    user = require_user(authorization)
    from app.history import get_history
    return {"history": get_history(user["id"], min(limit, 20))}

class ShoppingListRequest(BaseModel):
    """选中的菜（推荐结果的 matched_recipes 数组）"""
    recipes: list[dict] = []


@app.post("/api/shopping-list/generate")
def api_shopping_list(req: ShoppingListRequest, authorization: str | None = Header(default=None)):
    """购物清单：选中的菜 → 合并缺失食材 → 分类 → Markdown（并存历史）"""
    user = require_user(authorization)
    if not req.recipes:
        raise HTTPException(status_code=400, detail="请至少选择一道菜")
    from app.shopping import generate_shopping_list
    result = generate_shopping_list(req.recipes)
    # 存历史（方案：shopping_lists 表）
    import json as _json, time as _time
    from app.auth import _connect, _lock
    with _lock, _connect() as conn:
        conn.execute(
            "INSERT INTO shopping_lists (user_id, recipe_ids_json, merged_items_json, summary, created_at) "
            "VALUES (?,?,?,?,?)",
            (user["id"],
             _json.dumps([r.get("id", r.get("title", "")) for r in req.recipes], ensure_ascii=False),
             _json.dumps(result.get("categories", []), ensure_ascii=False),
             result.get("summary", ""), _time.time()),
        )
    return result


@app.get("/api/shopping-list/history")
def api_shopping_history(authorization: str | None = Header(default=None), limit: int = 10):
    """购物清单历史（最近 limit 条）"""
    user = require_user(authorization)
    import json as _json
    from app.auth import _connect, _lock
    with _lock, _connect() as conn:
        rows = conn.execute(
            "SELECT id, recipe_ids_json, merged_items_json, summary, created_at "
            "FROM shopping_lists WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user["id"], min(limit, 50)),
        ).fetchall()
    return {"history": [
        {"id": r[0], "recipe_ids": _json.loads(r[1] or "[]"),
         "categories": _json.loads(r[2] or "[]"), "summary": r[3] or "", "created_at": r[4]}
        for r in rows
    ]}


@app.get("/api/knowledge/search")
def api_knowledge_search(q: str = "", limit: int = 5):
    """厨艺知识搜索：刀工/预处理/技巧（如 ?q=切丝 / 苦瓜）"""
    from app.knowledge import search
    if not q.strip():
        return {"results": []}
    return {"results": search(q.strip(), limit=limit)}


@app.get("/api/knowledge")
def api_knowledge_list():
    """厨艺知识总数"""
    from app.knowledge import load_knowledge
    items = load_knowledge()
    return {"total": len(items), "categories": sorted({i.get("category", "厨艺知识") for i in items})}


@app.get("/api/recipes")
def api_recipes():
    recipes = load_recipes()
    return {"total": len(recipes), "recipes": [
        {k: r[k] for k in ("id", "title", "description", "difficulty", "calories_kcal",
                           "prep_time_minutes", "cook_time_minutes", "tags") if k in r}
        for r in recipes
    ]}


@app.get("/api/nutrition")
def api_nutrition(name: str):
    nut = lookup(name)
    if nut is None:
        raise HTTPException(status_code=404, detail=f"未找到食材: {name}")
    return {"name": name, "per_100g": nut}


@app.get("/")
def index():
    """前端：优先 React 构建产物 dist，回退旧版原生页面"""
    base = Path(__file__).resolve().parent.parent
    dist_index = base / "frontend-app" / "dist" / "index.html"
    if dist_index.exists():
        return FileResponse(dist_index)
    return FileResponse(base / "frontend" / "index.html")


# React 静态资源（dist/assets 等）
_dist_dir = Path(__file__).resolve().parent.parent / "frontend-app" / "dist"
if _dist_dir.exists():
    app.mount("/assets", StaticFiles(directory=_dist_dir / "assets"), name="assets")
