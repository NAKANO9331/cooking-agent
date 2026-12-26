"""工具呼叫守門：每一次工具執行前都會經過 check_tool_call

提示詞只能「請求」模型遵守，這裡用程式強制：
1. 每輪工具總數上限 MAX_TOOL_CALLS、同一工具上限 MAX_SAME_TOOL，避免原地打轉
2. 參數完全相同的重複呼叫直接擋下（結果已經在對話裡）
3. 推薦成功後不再跳選項按鈕：菜譜卡片已經有「就做這道」，再加按鈕會讓「第一道」指向不明
4. 扣庫存（mark_dish_cooked）必須有使用者的明確同意
被擋下的呼叫會回一則說明給模型，讓它改用既有結果作答，不會中斷對話。
"""
import json
import os
import re

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

MAX_TOOL_CALLS = int(os.getenv("AGENT_MAX_TOOL_CALLS", "8"))
MAX_SAME_TOOL = int(os.getenv("AGENT_MAX_SAME_TOOL", "2"))

CONSENT_TOOLS = frozenset({"mark_dish_cooked"})

BLOCK_MESSAGES = {
    "budget": "這一輪的工具次數已經用完，這次沒有執行。請用已經拿到的結果直接回答使用者。",
    "same_tool": "這一輪已經多次呼叫這個工具，這次沒有執行。請從已經拿到的結果挑選並回答，不要再呼叫它。",
    "duplicate": "同樣的呼叫這一輪已經做過，這次沒有執行。請直接使用先前的結果。",
    "after_recommend": "推薦的菜已經以卡片顯示，卡片上有「就做這道」按鈕，不需要再給選項。"
                       "請直接用 2–5 句文字，依卡片順序說明推薦了哪幾道和理由。",
    "consent": "還沒有得到使用者同意，沒有扣庫存。請先問使用者要不要扣庫存，得到同意後再執行。",
}

_NEGATIVE = re.compile(r"不要|不用|不必|不想|不行|不可以|先不|先別|先别|別扣|别扣|還沒|还没|等一下|等等|不扣|取消|算了")
_DEDUCT = re.compile(r"扣|(?:更新|減|减).{0,3}(?:庫存|库存|冰箱)")
_AFFIRM = re.compile(r"^\s*(?:好|可以|行|確定|确定|確認|确认|對|对|嗯|是|要|麻煩|麻烦|沒問題|没问题|當然|当然|ok|yes)", re.IGNORECASE)


def _text(message) -> str:
    return message.content if message is not None and isinstance(message.content, str) else ""


def current_turn(messages: list) -> list:
    """最後一則使用者訊息之後的訊息（這一輪）"""
    start = max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=-1)
    return messages[start + 1:]


def has_deduct_consent(messages: list) -> bool:
    """使用者主動要求扣庫存，或在助理問過要不要扣之後答應"""
    idx = max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=-1)
    if idx < 0:
        return False
    said = _text(messages[idx])
    if _NEGATIVE.search(said):
        return False
    if _DEDUCT.search(said):
        return True
    if not _AFFIRM.search(said):
        return False
    # 只看緊接在前的那一輪：助理有沒有問扣庫存（文字或選項按鈕）
    for m in reversed(messages[:idx]):
        if isinstance(m, HumanMessage):
            return False
        if _DEDUCT.search(_text(m)) and not isinstance(m, ToolMessage):
            return True
        if isinstance(m, AIMessage) and any(
                tc["name"] == "offer_choices" and _DEDUCT.search(json.dumps(tc.get("args") or {}, ensure_ascii=False))
                for tc in m.tool_calls or []):
            return True
    return False


def _signature(call: dict) -> str:
    return call["name"] + json.dumps(call.get("args") or {}, ensure_ascii=False, sort_keys=True)


def check_tool_call(call: dict, messages: list) -> str | None:
    """→ None 表示放行；否則回傳被擋的原因（BLOCK_MESSAGES 的 key）

    同一則 AI 訊息可以平行呼叫多個工具，所以依順序只看排在這個呼叫之前的
    """
    if call["name"] in CONSENT_TOOLS and not has_deduct_consent(messages):
        return "consent"
    turn = current_turn(messages)
    blocked = {m.tool_call_id for m in turn if isinstance(m, ToolMessage) and m.additional_kwargs.get("guard")}
    failed = {m.tool_call_id for m in turn if isinstance(m, ToolMessage) and m.status == "error"}
    earlier = []
    for m in turn:
        if not isinstance(m, AIMessage):
            continue
        for tc in m.tool_calls or []:
            if tc.get("id") == call.get("id"):
                break
            earlier.append(tc)
        else:
            continue
        break
    executed = [tc for tc in earlier if tc.get("id") not in blocked]
    if call["name"] == "offer_choices" and any(
            isinstance(m, ToolMessage) and m.name == "recommend_recipes" and m.artifact for m in turn):
        return "after_recommend"
    if any(_signature(tc) == _signature(call) for tc in executed if tc.get("id") not in failed):
        return "duplicate"
    if sum(tc["name"] == call["name"] for tc in executed) >= MAX_SAME_TOOL:
        return "same_tool"
    if len(executed) >= MAX_TOOL_CALLS:
        return "budget"
    return None


def guard_tool_call(request, execute):
    """ToolNode 的 wrap_tool_call：擋下時不執行工具，回說明給模型"""
    messages = request.state.get("messages", []) if isinstance(request.state, dict) else request.state
    reason = check_tool_call(request.tool_call, messages)
    if reason is None:
        return execute(request)
    return ToolMessage(BLOCK_MESSAGES[reason], tool_call_id=request.tool_call["id"],
                       name=request.tool_call["name"], additional_kwargs={"guard": reason})


def must_answer_now(messages: list) -> bool:
    """這一輪不該再給工具了：預算用完，或已經被擋過兩次還在呼叫"""
    turn = current_turn(messages)
    calls = sum(len(m.tool_calls or []) for m in turn if isinstance(m, AIMessage))
    blocked = sum(1 for m in turn if isinstance(m, ToolMessage) and m.additional_kwargs.get("guard"))
    return calls >= MAX_TOOL_CALLS or blocked >= 2
