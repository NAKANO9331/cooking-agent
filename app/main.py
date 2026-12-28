"""冰箱清库存（冰箱料理对话助理）- FastAPI 入口（多用户）

主要接口：
- POST /api/chat           对话机器人（多轮 + 工具调用 + 照片）{message, thread_id, image_base64?}
- POST /api/chat/stream    同上，串流回覆（SSE：status / delta / done / error）
- GET  /api/chat/{thread}  还原对话纪录；DELETE 清除该对话；POST …/rewind 撤回最后一轮（重新产生/编辑）
- GET  /api/chats          对话列表；PATCH /api/chats/{thread} 改名
- GET  /api/greeting       打开对话时的主动问候（时段、天气、快过期食材）+ 建议问题
- GET/PUT /api/profile     长期偏好（忌口/不吃辣/人数/厨具/喜欢吃/不喜欢吃）
- POST /api/feedback / /api/events、DELETE /api/analytics/me  使用者回馈与使用数据（app/core/analytics.py）
- GET  /api/analytics/summary|export  后台统计（需 ANALYTICS_ADMIN_TOKEN）
- GET/POST /api/access    邀请码检查（公开分享做用户测试时，见 app/core/access.py）
- POST /api/recommend      单轮消库存推荐（LangGraph 推荐流水线）{text, top_n?}
- POST /api/specify        指定点菜查缺补漏
- /api/fridge* /api/undo   冰箱 CRUD / 扣减 / 撤销
- POST /api/barcode/lookup|remember  扫条码进冰箱（Open Food Facts + 使用者确认过的对应，见 app/intake/barcode.py）
- 其余：备菜流水线、伙食账本、翻车救场、知识库、营养、价格…（见各路由）

台湾在地化：TaiwanLocaleMiddleware 在边界做「台湾繁体 ⇄ 内部简体标准名」转换（app/core/locale_tw.py）

对外错误讯息一律用通用说法：不把例外内容（含模型服务商、端点、设定名）带到介面上，细节只写进 log
"""
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.core.access import AccessMiddleware, check_code, client_ip, current_client_id, current_invite_user, limiter
from app.core.auth import AUTH_DISABLED, ANONYMOUS_USER, get_or_create_guest, get_user_by_token, init_db, login, register
from app.recommend.engine import recommend
from app.recommend.nutrition import lookup
from app.core.locale_tw import TaiwanLocaleMiddleware
from app.recommend.recipes import load_recipes

def _ensure_rag_index() -> None:
    """向量索引不存在时在背景建立（首次启动会下载 bge-small-zh 模型），不阻塞启动"""
    import threading

    def _build():
        try:
            from app.retrieval.rag import build_index, is_index_current
            if not is_index_current():
                logging.getLogger("uvicorn").info("RAG 索引为空或来源资料已更新，背景建立中… %s", build_index())
        except Exception as e:  # noqa: BLE001
            logging.getLogger("uvicorn").warning("RAG 索引建立失败（语意检索将退回关键词）：%s", e)

    if os.getenv("RAG_AUTO_BUILD", "1") == "1":
        threading.Thread(target=_build, daemon=True).start()


@asynccontextmanager
async def lifespan(_app):
    _ensure_rag_index()
    try:
        from app.core.analytics import purge_expired
        purge_expired()
    except Exception as e:  # noqa: BLE001 — 清理失败不影响启动
        logging.getLogger("uvicorn").warning("清除过期使用数据失败：%s", e)
    try:
        yield
    finally:
        from app.core.auth import close_database_pool
        from app.agent.chat import close_checkpointer
        close_checkpointer()
        close_database_pool()


app = FastAPI(title="冰箱清庫存：冰箱料理對話助理", version="0.2.0", lifespan=lifespan)
# 对话讯息保留原文给 LLM 理解（工具层自行正规化）；其余请求/回应在边界转换用语
app.add_middleware(TaiwanLocaleMiddleware, skip_request_paths=("/api/chat", "/api/feedback", "/api/events", "/api/access"))
# 最外层：邀请码、限流、每台装置的访客身分（后加入的中介层在外层）
app.add_middleware(AccessMiddleware)
init_db()


class AuthRequest(BaseModel):
    username: str
    password: str


class RecommendRequest(BaseModel):
    text: str
    top_n: int = 3
    use_fridge: bool = True      # 推荐时叠加冰箱库存
    save_to_fridge: bool = True  # 推荐后把本次食材存回冰箱
    meal: str | None = None      # 时段：breakfast / lunch / dinner / late_night


class FridgeItemRequest(BaseModel):
    name: str
    amount: str = "1"
    unit: str = "g"
    shelf_days: int | None = Field(default=None, ge=0, le=3650)   # 还能放几天；不填按食材类型


class FridgeRemoveRequest(BaseModel):
    name: str


def user_location(x_user_city: str | None = Header(default=None),
                  x_user_location: str | None = Header(default=None)) -> dict:
    """前端随请求带来的使用者位置（查天气、调整推荐用）：
    X-User-City 手动选的县市（URL 编码，白名单检查）优先；否则 X-User-Location「纬度,经度」（浏览器定位）"""
    from urllib.parse import unquote

    from app.core.envtools import normalize_city
    city = normalize_city(unquote(x_user_city)) if x_user_city else None
    if city:
        return {"city": city}
    try:
        lat, lon = (float(v) for v in (x_user_location or "").split(","))
    except ValueError:
        return {}
    if -90 <= lat <= 90 and -180 <= lon <= 180:
        return {"lat": round(lat, 2), "lon": round(lon, 2)}
    return {}


def require_user(authorization: str | None = Header(default=None)) -> dict:
    """鉴权：匿名模式（AUTH_DISABLED=1）下，带个人邀请码 → 该受测者的帐号；
    否则每台装置是独立的访客（依 X-Client-Id，没带就是共用访客 0）。非匿名模式校验 Bearer token"""
    if AUTH_DISABLED:
        invited = current_invite_user.get()
        if invited:
            return invited
        cid = current_client_id.get()
        return get_or_create_guest(cid) if cid else ANONYMOUS_USER
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="请先登录")
    user = get_user_by_token(authorization[7:].strip())
    if user is None:
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")
    return user


class AccessRequest(BaseModel):
    code: str = ""


@app.get("/api/access")
def api_access_status(x_access_code: str | None = Header(default=None)):
    """前端启动时检查：是否需要邀请码、目前带的邀请码是否正确"""
    from app.core.access import access_required, lookup_invite
    invite = lookup_invite(x_access_code) if x_access_code else None
    return {"required": access_required(), "ok": check_code(x_access_code), "label": invite["label"] if invite else None}


@app.post("/api/access")
def api_access_verify(req: AccessRequest, request: Request):
    """验证使用者输入的邀请码（同一个 IP 猜错太多次会被暂时挡下）"""
    ip = client_ip(request.scope)
    if limiter.code_blocked(ip):
        raise HTTPException(status_code=429, detail="嘗試太多次，請 10 分鐘後再試")
    from app.core.access import lookup_invite
    ok = check_code(req.code)
    if not ok:
        limiter.code_failed(ip)
    invite = lookup_invite(req.code) if ok else None
    return {"ok": ok, "label": invite["label"] if invite else None}


@app.get("/api/health")
def health():
    from app.core.models import chat_ready, vision_ready
    return {"status": "ok", "version": os.getenv("VERCEL_GIT_COMMIT_SHA", "")[:7] or "dev", "chat_ready": chat_ready(),
            "vision_ready": vision_ready()}


# ---------- 对话机器人 ----------

class ChatRequest(BaseModel):
    message: str = ""
    thread_id: str = "default"
    image_base64: str | None = None
    meal: str | None = None      # 介面选的时段：breakfast / lunch / dinner / late_night（不填 = 不指定）


SERVICE_UNAVAILABLE = "系統暫時忙不過來，請稍後再試"


def _check_thread_id(thread_id: str) -> str:
    tid = (thread_id or "default").strip()
    if not tid or len(tid) > 64 or not all(c.isalnum() or c in "-_" for c in tid):
        raise HTTPException(status_code=400, detail="thread_id 只能包含英數字、- 與 _（最長 64 字）")
    return tid


def _chat_recorder(turn_id: str, user: dict, thread_id: str, req: "ChatRequest", x_client_id, x_analytics_consent):
    """依使用者同意等级记录本轮指标（app/core/analytics.py）；失败不影响对话"""
    from app.core import analytics
    started = time.monotonic()

    def _record(status: str, error_type: str | None = None, result: dict | None = None) -> None:
        try:
            analytics.record_turn(
                turn_id, user["id"], x_client_id, thread_id, x_analytics_consent,
                latency_ms=int((time.monotonic() - started) * 1000), status=status, error_type=error_type,
                message=req.message, reply=(result or {}).get("reply", ""), has_image=bool(req.image_base64),
                signals=(result or {}).get("signals"))
        except Exception:  # noqa: BLE001 — 数据收集失败不影响对话
            logging.getLogger("uvicorn").exception("analytics record_turn failed")
    return _record


def _validate_chat(req: "ChatRequest") -> str:
    if req.image_base64 and len(req.image_base64) < 100:
        raise HTTPException(status_code=400, detail="圖片資料無效")
    if not (req.message or "").strip() and not req.image_base64:
        raise HTTPException(status_code=400, detail="訊息不能是空的")
    return _check_thread_id(req.thread_id)


@app.post("/api/chat")
def api_chat(req: ChatRequest, authorization: str | None = Header(default=None),
             x_client_id: str | None = Header(default=None),
             x_analytics_consent: str | None = Header(default=None),
             location: dict = Depends(user_location)):
    """对话：多轮记忆 + 工具调用（推荐/查菜/知识/冰箱/购物清单…）+ 照片辨识

    回传 turn_id 供前端送评分（有帮助／没帮助）、suggestions 快捷回覆、thread 对话标题
    """
    user = require_user(authorization)
    thread_id = _validate_chat(req)
    from app.core import analytics
    from app.agent.chat import chat
    turn_id = analytics.new_turn_id()
    _record = _chat_recorder(turn_id, user, thread_id, req, x_client_id, x_analytics_consent)
    from app.agent.chat import ThreadBusy, UserInputError
    try:
        result = chat(user["id"], thread_id, req.message, req.image_base64, location=location, meal=req.meal)
    except UserInputError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ThreadBusy:
        raise HTTPException(status_code=409, detail="上一則回覆還在處理，請稍後再試")
    except Exception as e:  # noqa: BLE001 — 未设定 API Key、模型服务出错等：细节只进 log
        logging.getLogger("uvicorn").exception("chat failed")
        _record("error", type(e).__name__)
        raise HTTPException(status_code=503, detail=SERVICE_UNAVAILABLE)
    _record("ok", result=result)
    result.pop("signals", None)
    return {**result, "turn_id": turn_id}


def _sse(event: str, data: dict) -> str:
    import json
    from app.core.locale_tw import convert, to_display
    return f"event: {event}\ndata: {json.dumps(convert(data, to_display), ensure_ascii=False)}\n\n"


@app.post("/api/chat/stream")
async def api_chat_stream(req: ChatRequest, authorization: str | None = Header(default=None),
                          x_client_id: str | None = Header(default=None),
                          x_analytics_consent: str | None = Header(default=None),
                          location: dict = Depends(user_location)):
    """串流对话（Server-Sent Events）：回覆一边产生一边显示，工具执行时显示「查食谱中…」

    事件：status {label} / delta {text} / done {reply, cards, tools_used, suggestions, thread, turn_id} / error {message}
    使用者按「停止」= 前端中断连线：这一轮跑完当下这一步就结束（不再执行工具），已执行的工具仍有效、可撤销
    """
    import asyncio

    from starlette.concurrency import run_in_threadpool
    user = await run_in_threadpool(require_user, authorization)   # 匿名访客要查/建资料库，别卡住事件循环
    thread_id = _validate_chat(req)
    from app.core import analytics
    from app.agent.chat import _DONE, ThreadBusy, UserInputError, start_stream
    turn_id = analytics.new_turn_id()
    _record = _chat_recorder(turn_id, user, thread_id, req, x_client_id, x_analytics_consent)
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def emit(event, data):
        loop.call_soon_threadsafe(queue.put_nowait, (event, data))

    def on_finish(status, result, error):
        if status == "error":
            if not isinstance(error, (UserInputError, ThreadBusy)):
                logging.getLogger("uvicorn").error("chat stream failed", exc_info=error)
            _record("error", type(error).__name__)
        else:
            _record(status, result=result)

    cancel = start_stream(user["id"], thread_id, req.message, req.image_base64, location, emit, on_finish, meal=req.meal)

    async def events():
        try:
            while True:
                event, data = await queue.get()
                if event is _DONE:
                    return
                if event == "error":
                    msg = str(data) if isinstance(data, UserInputError) else (
                        "上一則回覆還在處理，請稍後再試" if isinstance(data, ThreadBusy) else SERVICE_UNAVAILABLE)
                    yield _sse("error", {"message": msg})
                    continue
                if event == "done":
                    data = {k: v for k, v in data.items() if k != "signals"} | {"turn_id": turn_id}
                yield _sse(event, data)
        finally:
            cancel.set()   # 前端断线（按停止）也会走到这里；正常结束时这一轮已经跑完，set 没有影响

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/chat/{thread_id}")
def api_chat_history(thread_id: str, authorization: str | None = Header(default=None)):
    user = require_user(authorization)
    from app.agent.chat import get_history
    from app.agent.chat_threads import ensure_thread
    tid = _check_thread_id(thread_id)
    messages = get_history(user["id"], tid)
    first_user = next((m["content"] for m in messages if m["role"] == "user"), None)
    if first_user:
        ensure_thread(user["id"], tid, first_user)   # 改版前的对话补进对话列表
    return {"thread_id": thread_id, "messages": messages}


@app.delete("/api/chat/{thread_id}")
def api_chat_reset(thread_id: str, authorization: str | None = Header(default=None)):
    user = require_user(authorization)
    from app.agent.chat import reset_thread
    reset_thread(user["id"], _check_thread_id(thread_id))
    return {"status": "ok"}


class RewindRequest(BaseModel):
    expect: str | None = None    # 画面上最后一则使用者讯息；对不上就不删（409）


@app.post("/api/chat/{thread_id}/rewind")
def api_chat_rewind(thread_id: str, req: RewindRequest | None = None,
                    authorization: str | None = Header(default=None)):
    """撤回最后一轮（使用者讯息与回覆），回传那则讯息；前端接着用原文（重新产生）或改过的文字（编辑）再送一次"""
    user = require_user(authorization)
    from app.agent.chat import RewindMismatch, ThreadBusy, rewind_last_turn
    try:
        text = rewind_last_turn(user["id"], _check_thread_id(thread_id), (req.expect if req else None))
    except RewindMismatch:
        raise HTTPException(status_code=409, detail="最後一則訊息不一致，沒有撤回")
    except ThreadBusy:
        raise HTTPException(status_code=409, detail="上一則回覆還在處理，請稍後再試")
    if text is None:
        raise HTTPException(status_code=404, detail="沒有可以重來的訊息")
    return {"message": text}


class ThreadRenameRequest(BaseModel):
    title: str = Field(max_length=100)


@app.get("/api/chats")
def api_chat_list(authorization: str | None = Header(default=None)):
    user = require_user(authorization)
    from app.agent.chat_threads import list_threads
    return {"threads": list_threads(user["id"])}


@app.patch("/api/chats/{thread_id}")
def api_chat_rename(thread_id: str, req: ThreadRenameRequest, authorization: str | None = Header(default=None)):
    user = require_user(authorization)
    from app.agent.chat_threads import rename_thread
    try:
        ok = rename_thread(user["id"], _check_thread_id(thread_id), req.title)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not ok:
        raise HTTPException(status_code=404, detail="找不到這段對話")
    return {"status": "ok"}


@app.get("/api/greeting")
def api_greeting(authorization: str | None = Header(default=None), location: dict = Depends(user_location)):
    """打开对话时的主动问候：依时段、天气、快过期的食材给开场白与建议问题（规则式，不呼叫模型）"""
    user = require_user(authorization)
    from app.agent.chat_extras import greeting
    return greeting(user["id"], location)


# ---------- 使用者回馈与使用数据（用于后续优化） ----------

class FeedbackRequest(BaseModel):
    turn_id: str
    rating: int                 # 1 = 有帮助，-1 = 没帮助
    tags: list[str] = []
    comment: str = ""


@app.post("/api/feedback")
def api_feedback(req: FeedbackRequest, authorization: str | None = Header(default=None),
                 x_client_id: str | None = Header(default=None)):
    """使用者对某则回覆的评分（使用者主动送出，不受同意等级限制）"""
    user = require_user(authorization)
    from app.core import analytics
    if not analytics.enabled():
        return {"status": "disabled"}
    try:
        return {"status": "ok", **analytics.record_feedback(user["id"], x_client_id, req.turn_id, req.rating,
                                                             req.tags, req.comment)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=404, detail=str(e))


class EventRequest(BaseModel):
    name: str
    props: dict = {}


@app.post("/api/events")
def api_event(req: EventRequest, authorization: str | None = Header(default=None),
              x_client_id: str | None = Header(default=None),
              x_analytics_consent: str | None = Header(default=None)):
    """功能使用事件（白名单）"""
    user = require_user(authorization)
    from app.core import analytics
    try:
        recorded = analytics.record_event(user["id"], x_client_id, x_analytics_consent, req.name, req.props)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"status": "ok" if recorded else "skipped"}


@app.delete("/api/analytics/me")
def api_analytics_delete_me(authorization: str | None = Header(default=None),
                            x_client_id: str | None = Header(default=None)):
    """删除本人所有被收集的资料（个资法：当事人请求删除）"""
    user = require_user(authorization)
    from app.core.analytics import delete_my_data
    return {"status": "ok", "deleted": delete_my_data(user["id"], x_client_id)}


def require_admin(x_admin_token: str | None = Header(default=None)) -> None:
    from app.core.analytics import check_admin
    if not check_admin(x_admin_token):
        raise HTTPException(status_code=403, detail="需要管理員權杖（ANALYTICS_ADMIN_TOKEN）")


@app.get("/api/analytics/summary", dependencies=[Depends(require_admin)])
def api_analytics_summary(days: int = 30):
    """后台统计：满意度、各工具好评率、延迟、错误率、找不到的菜…"""
    from app.core.analytics import summary
    return summary(max(1, min(days, 365)))


@app.get("/api/analytics/export", dependencies=[Depends(require_admin)])
def api_analytics_export(kind: str = "turns", days: int = 30):
    """原始资料汇出（turns / feedback / events）"""
    from app.core.analytics import export
    try:
        return {"kind": kind, "rows": export(kind, max(1, min(days, 365)))}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class ProfileRequest(BaseModel):
    restrictions: list[str] | None = None
    no_spicy: bool | None = None
    household_size: int | None = None
    appliances: list[str] | None = None
    likes: list[str] | None = None       # 我喜欢吃（完整清单，覆盖）
    dislikes: list[str] | None = None    # 我不喜欢吃（完整清单，覆盖）


@app.get("/api/profile")
def api_profile(authorization: str | None = Header(default=None)):
    from app.kitchen.profile import get_profile
    return get_profile(require_user(authorization)["id"])


@app.put("/api/profile")
def api_profile_update(req: ProfileRequest, authorization: str | None = Header(default=None)):
    """前端设定页：restrictions / likes / dislikes 传完整清单（覆盖）"""
    user = require_user(authorization)
    from app.core.locale_tw import normalize_appliance
    from app.kitchen.profile import get_profile, update_profile
    current = get_profile(user["id"])["restrictions"]
    add = remove = None
    if req.restrictions is not None:
        new = [r.strip() for r in req.restrictions if r.strip()]
        add, remove = new, [r for r in current if r not in new]
    return update_profile(user["id"], add_restrictions=add, remove_restrictions=remove,
                          no_spicy=req.no_spicy, household_size=req.household_size,
                          appliances=[normalize_appliance(a) for a in req.appliances] if req.appliances is not None else None,
                          likes=req.likes, dislikes=req.dislikes)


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
def api_recommend(req: RecommendRequest, authorization: str | None = Header(default=None),
                  location: dict = Depends(user_location)):
    user = require_user(authorization)
    try:
        # 第二阶段：LangGraph 状态机（Guardrail→环境→RAG→规则→反思→输出）
        from app.recommend.graph import run_graph
        return run_graph(req.text, user_id=user["id"], top_n=req.top_n,
                         mode="fridge", thread_id=f"r{user['id']}", save_to_fridge=req.save_to_fridge,
                         use_fridge=req.use_fridge,
                         location=location, meal=req.meal)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:  # noqa: BLE001
        # 状态机异常时回退旧引擎（可靠性兜底）
        from app.recommend.engine import recommend
        try:
            return recommend(req.text, top_n=req.top_n, user_id=user["id"],
                             use_fridge=req.use_fridge, save_to_fridge=req.save_to_fridge)
        except ValueError as e2:
            raise HTTPException(status_code=400, detail=str(e2))
        except Exception:  # noqa: BLE001
            logging.getLogger("uvicorn").exception("recommend failed (graph: %r)", e)
            raise HTTPException(status_code=503, detail=SERVICE_UNAVAILABLE)


class SpecifyRequest(BaseModel):
    dish: str
    use_fridge: bool = True


@app.post("/api/specify")
def api_specify(req: SpecifyRequest, authorization: str | None = Header(default=None)):
    """指定点菜（查缺补漏）：点菜 → 对照冰箱算差额"""
    user = require_user(authorization)
    from app.recommend.engine import specify
    try:
        return specify(req.dish, user_id=user["id"], use_fridge=req.use_fridge)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class PrepRequest(BaseModel):
    recipes: list[dict]


@app.post("/api/prep-checklist")
def api_prep_checklist(req: PrepRequest):
    """备菜流水线：选中菜谱 → 洗切/腌制/调汁/开火 时间线 + Master Timeline"""
    from app.recommend.prep import build_master_timeline, build_prep_checklist
    checklist = build_prep_checklist(req.recipes)
    timeline = build_master_timeline(req.recipes)
    return {"checklist": checklist, "master_timeline": timeline}


@app.get("/api/env/context")
def api_env_context(lat: float | None = None, lon: float | None = None, city: str | None = None,
                    location: dict = Depends(user_location)):
    """环境上下文（时间/天气/位置，前台展示用）：query 参数优先，否则用请求标头里的使用者位置"""
    from app.core.envtools import build_env_context
    if city or (lat is not None and lon is not None):
        location = {"city": city, "lat": lat, "lon": lon}
    return build_env_context(**location)


@app.get("/api/rag/search")
def api_rag_search(q: str = "", k: int = 5):
    """RAG 语义检索（菜谱/代换/知识）"""
    from app.retrieval.rag import search
    if not q.strip():
        return {"results": []}
    return {"results": search(q.strip(), k=min(k, 10))}


@app.get("/api/substitutions")
def api_substitutions(name: str):
    """查食材代换方案"""
    from app.retrieval.rag import get_substitution, search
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
        from app.intake.vision import parse_fridge_image
        items = parse_fridge_image(req.image_base64)
        if not items:
            return {"items": [], "message": "没有辨识到食材，试试拍清楚一点、光线好一点"}
        return {"items": items, "message": f"辨识到 {len(items)} 种食材，名称、数量和到期日都可以直接修改"}
    except Exception:  # noqa: BLE001
        logging.getLogger("uvicorn").exception("vision failed")
        raise HTTPException(status_code=503, detail="照片辨識暫時無法使用，請稍後再試，或直接輸入食材")


class BarcodeRequest(BaseModel):
    code: str = Field(max_length=32)


class BarcodeMapping(BaseModel):
    code: str = Field(max_length=32)
    name: str = Field(max_length=40)
    amount: float | None = Field(default=None, gt=0, le=100000)   # 一包多少；不确定就不给
    unit: str = Field(default="", max_length=10)


class BarcodeRememberRequest(BaseModel):
    items: list[BarcodeMapping] = Field(max_length=50)


@app.post("/api/barcode/lookup")
def api_barcode_lookup(req: BarcodeRequest, authorization: str | None = Header(default=None)):
    """扫条码 → 食材名/数量/保存天数（自己确认过的 → 快取 → Open Food Facts）"""
    user = require_user(authorization)
    from app.intake.barcode import lookup
    try:
        return lookup(user["id"], req.code)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/barcode/remember")
def api_barcode_remember(req: BarcodeRememberRequest, authorization: str | None = Header(default=None)):
    """放进冰箱时记住「条码 → 食材」，下次扫同一个商品直接认得"""
    user = require_user(authorization)
    from app.intake.barcode import remember
    saved = sum(remember(user["id"], m.code, m.name, m.amount, m.unit) for m in req.items)
    return {"saved": saved}


# ---------- 优化 1.0：翻车救场 / 膳食分 / 口感平衡 / 季节平替 / 战报 ----------

@app.get("/api/rescue")
def api_rescue(problem: str = ""):
    """翻车救场：咸了/酸了/太辣... → 紧急补救公式"""
    from app.recommend.optimize import rescue_suggestion
    return {"results": rescue_suggestion(problem)}


class RecipesRequest(BaseModel):
    recipes: list[dict] = []


@app.post("/api/diet-score")
def api_diet_score(req: RecipesRequest):
    """膳食平衡分（1-100）"""
    from app.recommend.optimize import diet_score
    return {"scores": [{"title": r.get("title", ""), **diet_score(r)} for r in req.recipes]}


@app.post("/api/texture-balance")
def api_texture_balance(req: RecipesRequest):
    """菜单口感平衡（有干有湿有汤有菜）"""
    from app.recommend.optimize import texture_balance
    return texture_balance(req.recipes)


@app.post("/api/seasonal")
def api_seasonal(req: RecipesRequest):
    """季节价格平替建议"""
    from app.recommend.optimize import seasonal_suggestion
    all_ings = []
    for r in req.recipes:
        all_ings.extend(r.get("ingredients_used") or r.get("ingredients", []))
    return {"suggestions": seasonal_suggestion(all_ings)}


class RecipeIdRequest(BaseModel):
    recipe_id: str


@app.post("/api/cook-report")
def api_cook_report(req: RecipeIdRequest):
    """烹饪成就战报（做完菜后）"""
    from app.recommend.optimize import cook_report
    from app.recommend.recipes import get_recipe
    recipe = get_recipe(req.recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail=f"未找到菜谱: {req.recipe_id}")
    return cook_report(recipe, [], [])


@app.get("/api/fridge")
def api_fridge_get(authorization: str | None = Header(default=None)):
    """我的冰箱库存"""
    user = require_user(authorization)
    from app.kitchen.fridge import get_fridge
    return {"items": get_fridge(user["id"])}


@app.post("/api/fridge/items")
def api_fridge_add(req: FridgeItemRequest, authorization: str | None = Header(default=None)):
    """添加/更新食材"""
    user = require_user(authorization)
    from app.kitchen.fridge import add_item
    try:
        items = add_item(user["id"], req.name, req.amount, req.unit, req.shelf_days)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"items": items}


@app.delete("/api/fridge/items")
def api_fridge_remove(req: FridgeRemoveRequest, authorization: str | None = Header(default=None)):
    """删除食材"""
    user = require_user(authorization)
    from app.kitchen.fridge import remove_item
    return {"items": remove_item(user["id"], req.name)}


@app.delete("/api/fridge")
def api_fridge_clear(authorization: str | None = Header(default=None)):
    """清空冰箱（HITL：前端确认 + 可撤销）"""
    user = require_user(authorization)
    from app.kitchen.fridge import clear, get_fridge
    from app.kitchen.history import log_operation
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
    from app.kitchen.fridge import consume, get_fridge
    from app.kitchen.history import log_operation
    from app.recommend.recipes import get_recipe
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
    from app.kitchen.history import undo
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
    from app.kitchen.history import get_history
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
    from app.kitchen.shopping import generate_shopping_list
    result = generate_shopping_list(req.recipes)
    from app.kitchen.shopping import save_history
    save_history(user["id"], req.recipes, result)
    return result


@app.get("/api/shopping-list/history")
def api_shopping_history(authorization: str | None = Header(default=None), limit: int = 10):
    """购物清单历史（最近 limit 条）"""
    user = require_user(authorization)
    import json as _json
    from app.core.auth import _connect, _lock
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
    from app.retrieval.knowledge import search
    if not q.strip():
        return {"results": []}
    return {"results": search(q.strip(), limit=limit)}


@app.get("/api/knowledge")
def api_knowledge_list():
    """厨艺知识总数"""
    from app.retrieval.knowledge import load_knowledge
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
    """前端：React 建置產物；尚未建置時提示做法"""
    dist_index = Path(__file__).resolve().parent.parent / "frontend" / "dist" / "index.html"
    if dist_index.exists():
        return FileResponse(dist_index)
    raise HTTPException(status_code=503, detail="前端尚未建置，請執行：cd frontend && npm ci && npm run build")


# React 静态资源（dist/assets 等）
_dist_dir = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if _dist_dir.exists():
    app.mount("/assets", StaticFiles(directory=_dist_dir / "assets"), name="assets")
