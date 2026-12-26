"""回覆檢查：助理的最後回覆送出前，用規則核對「說的」與「做的」是否一致

只查能用程式確定的事，不額外呼叫模型；發現問題才請模型重寫一次，仍有問題就補上更正說明。
- empty     ：沒有任何文字
- action    ：宣稱改了冰箱／扣了庫存／記了偏好／撤銷了，但這段對話沒有對應的成功工具結果
- citation  ：引用了不存在的來源編號
- price     ：報了價格（系統沒有價格資料）
另外，推薦菜色的回覆過長時由 shorten 刪去次要句子（卡片已有細節），不呼叫模型。
"""
import json
import re

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app.agent.guard import current_turn

MAX_REVISIONS = 1

_NOT_DONE = re.compile(r"沒有|没有|還沒|还没|尚未|要不要|要我|需要我|是否|如果|可以幫|可以帮|嗎|吗|？|\?|之後|之后|之前|先前|上次")
_CLAIMS = {
    "fridge": (re.compile(r"(?:已經?|已经|都|幫你|帮你|替你).{0,14}(?:放進|放进|加進|加进|記進|记进|存進|存进|加到|移出|移除).{0,6}(?:冰箱|庫存|库存)?(?:了|囉|啦)|"
                          r"(?:已經?|已经|幫你|帮你).{0,14}(?:記進|记进|放進|放进|加進|加进|存進|存进)冰箱"),
               frozenset({"update_fridge", "recommend_recipes", "undo_last_action", "mark_dish_cooked"})),
    "deduct": (re.compile(r"(?:已經?|已经|都|幫你|帮你).{0,14}扣(?:好|掉|除|減|减|完)?了?|庫存.{0,6}扣好了"),
               frozenset({"mark_dish_cooked"})),
    "preference": (re.compile(r"(?:已經?|已经|幫你|帮你).{0,6}(?:記住|记住|記下|记下).{0,16}(?:過敏|过敏|忌口|偏好|口味|不吃|喜歡|喜欢)"),
                   frozenset({"update_preferences"})),
    "undo": (re.compile(r"(?:已經?|已经|幫你|帮你).{0,4}(?:撤銷|撤销|復原|复原)(?:了|好|完)"),
             frozenset({"undo_last_action"})),
}
_PRICE = re.compile(r"\d[\d,]*\s*(?:元|塊錢|块钱|台幣|台币|新台幣)")
_CITATION = re.compile(r"〔(\d+)〕")
_SENTENCE = re.compile(r"[^。！？!?\n]+[。！？!?]?")

CRITIQUES = {
    "empty": "你沒有給任何文字回覆。請用 1–3 句話回答使用者。",
    "fridge": "你說已經更動冰箱，但沒有對應的工具結果。沒做就不要說做了；要做請呼叫 update_fridge。",
    "deduct": "你說已經扣庫存，但沒有執行 mark_dish_cooked。請改成詢問使用者要不要扣庫存。",
    "preference": "你說已經記住偏好，但沒有執行 update_preferences。要記請呼叫工具，否則不要這樣說。",
    "undo": "你說已經撤銷，但沒有執行 undo_last_action。",
    "citation": "你引用了不存在的來源編號。只能引用工具結果裡有的 ref；沒有來源就不要標編號。",
    "price": "系統沒有價格資料，不能報價格或花費。請拿掉金額。",
}
CORRECTIONS = {
    "fridge": "更正：這次其實還沒有更動冰箱，需要的話跟我說一聲。",
    "deduct": "更正：這次還沒有扣庫存，要扣的話跟我說「幫我扣庫存」。",
    "preference": "更正：這個偏好還沒有存下來，請再跟我說一次。",
    "undo": "更正：這次沒有撤銷任何操作。",
    "price": "提醒：目前沒有價格資料，上面的金額請不要當作參考。",
}
EMPTY_REPLY = "我這次沒有整理出答案，可以換個方式再說一次嗎？"


def _successful_tools(messages: list) -> set[str]:
    return {m.name for m in messages if isinstance(m, ToolMessage)
            and m.status != "error" and not m.additional_kwargs.get("guard")}


def _source_count(messages: list) -> int:
    """對話中出現過的最大來源編號（追問時可能引用前一輪的來源）"""
    top = 0
    for m in messages:
        if isinstance(m, ToolMessage) and m.name == "search_cooking_knowledge":
            try:
                rows = json.loads(m.content)
            except (TypeError, ValueError):
                continue
            if isinstance(rows, list):
                top = max([top, *(int(r.get("ref", 0)) for r in rows if isinstance(r, dict))])
    return top


def find_issues(messages: list) -> list[str]:
    """最後一則助理回覆的問題（沒有問題回空清單）"""
    if not messages or not isinstance(messages[-1], AIMessage) or messages[-1].tool_calls:
        return []
    reply = messages[-1].content if isinstance(messages[-1].content, str) else ""
    if not reply.strip():
        return ["empty"]
    issues = []
    done = _successful_tools(current_turn(messages))
    if "update_preferences" in _successful_tools(messages):
        done = done | {"update_preferences"}   # 偏好長期有效，之前記過的可以再提
    for key, (pattern, tools) in _CLAIMS.items():
        if done & tools:
            continue
        if any(pattern.search(s) and not _NOT_DONE.search(s) for s in _SENTENCE.findall(reply)):
            issues.append(key)
    cited = [int(n) for n in _CITATION.findall(reply)]
    if cited and max(cited) > _source_count(messages):
        issues.append("citation")
    asked = next((m.content for m in reversed(messages) if isinstance(m, HumanMessage)), "")
    prices = [p for p in _PRICE.findall(reply) if p not in str(asked)]   # 使用者自己說的預算可以複述
    if prices:
        issues.append("price")
    return issues


def critique(issues: list[str]) -> str:
    return "\n".join(f"- {CRITIQUES[i]}" for i in issues)


def correct(reply: str, issues: list[str]) -> str:
    """重寫後仍有問題：不再呼叫模型，直接修正文字"""
    if "empty" in issues:
        return EMPTY_REPLY
    if "citation" in issues:
        reply = _CITATION.sub("", reply)
    notes = [CORRECTIONS[i] for i in issues if i in CORRECTIONS]
    return reply + ("\n\n" + "\n".join(notes) if notes else "")


MAX_RECOMMEND_CHARS = 210
_KEEP = re.compile(r"過敏|过敏|忌口|不吃|避開|避开|記下|记下|記住|记住|記進|记进|到期|過期|过期|撤銷|撤销|更正|沒用到|没用到|用不到|找不到|放寬|放宽")


def _recommended_titles(messages: list) -> list[str]:
    """這一輪推薦的菜名；另外查了步驟時回空清單（步驟本來就需要較長的文字）"""
    turn = current_turn(messages)
    if any(isinstance(m, ToolMessage) and m.name == "get_recipe_steps" for m in turn):
        return []
    titles = []
    for m in turn:
        if isinstance(m, ToolMessage) and m.name == "recommend_recipes":
            try:
                titles += [r["title"] for r in json.loads(m.content)["recipes"]]
            except (TypeError, ValueError, KeyError):
                continue
    return titles


def shorten(reply: str, titles: list[str], limit: int = MAX_RECOMMEND_CHARS) -> str:
    """從後面往前刪句子直到不超過 limit。含菜名的行保留第一句；忌口、到期、撤銷等提醒最後才刪"""
    if not titles or len(reply) <= limit:
        return reply
    lines = [_SENTENCE.findall(x) for x in reply.split("\n")]

    def text() -> str:
        return re.sub(r"\n{3,}", "\n\n", "\n".join("".join(x) for x in lines)).strip()

    for keep_notes in (True, False):
        for i in range(len(lines) - 1, -1, -1):
            has_title = any(t in "".join(lines[i]) for t in titles)
            for j in range(len(lines[i]) - 1, -1, -1):
                if len(text()) <= limit:
                    return text()
                if (has_title and j == 0) or any(t in lines[i][j] for t in titles):
                    continue
                if keep_notes and _KEEP.search(lines[i][j]):
                    continue
                if lines[i][j].rstrip().endswith(("：", ":")):     # 清單的開頭語
                    continue
                del lines[i][j]
    return text()


def shorten_last(messages: list) -> str | None:
    """最後一則回覆需要縮短時，回傳縮短後的文字"""
    if not messages or not isinstance(messages[-1], AIMessage) or messages[-1].tool_calls:
        return None
    reply = messages[-1].content if isinstance(messages[-1].content, str) else ""
    out = shorten(reply, _recommended_titles(messages))
    return out if out != reply else None
