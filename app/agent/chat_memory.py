"""对话的「中期」与「跨对话」记忆

1. 对话摘要（同一段对话变长时）：
   原本只保留最近 30 则讯息，更早的直接丢掉，模型会忘记「一开始说过不吃辣、3 个人吃」。
   现在未摘要的讯息超过 SUMMARY_TRIGGER 则时，把较早的部分（保留最近 KEEP_RECENT 则原文）
   交给模型整理成摘要，之后每一轮把摘要放进系统提示；画面上的对话纪录不受影响。
   摘要存在 chat_summaries（key = checkpointer 的 thread key「u{user}:{thread}」），upto = 已摘要到第几则。

2. 近期纪录（跨对话）：最近做过的菜（扣库存的操作纪录）与最近其他对话的主题，
   放进系统提示与开场问候，让助理能问「上次做的三杯鸡还顺利吗？」。
"""
import logging
import os
import re
import time

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from app.core.auth import _connect, _lock
from app.core.locale_tw import to_display

SUMMARY_TRIGGER = int(os.getenv("CHAT_SUMMARY_TRIGGER", "24"))
KEEP_RECENT = int(os.getenv("CHAT_SUMMARY_KEEP", "12"))
SUMMARY_MAX_CHARS = 800
RECENT_DAYS = 14
ASK_ABOUT_DISH_DAYS = 3   # 这几天内做过的菜，开场问候会问做得怎么样

SUMMARY_PROMPT = """【對話摘要任務】你負責把料理助理與使用者的較早對話整理成摘要，給助理之後參考。
用繁體中文、台灣用語，條列，300 字以內，只寫對之後有用的事實：
- 使用者的需求與條件（時間、口味、不吃辣、幾個人吃、場合…）
- 推薦過、使用者選定或做過的菜（保留菜名與 recipe_id）
- 冰箱或偏好的變更、購物清單
- 還沒完成的事（例如說要等等再決定）
不要寫寒暄、不要評論、不要編造對話裡沒有的內容。"""


def _ensure_table() -> None:
    with _lock, _connect() as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS chat_summaries (
            thread_key TEXT PRIMARY KEY,
            summary TEXT NOT NULL,
            upto INTEGER NOT NULL,
            updated_at REAL NOT NULL
        )""")
        conn.commit()


def get_summary(thread_key: str) -> tuple[str, int]:
    _ensure_table()
    with _lock, _connect() as conn:
        row = conn.execute("SELECT summary, upto FROM chat_summaries WHERE thread_key=?", (thread_key,)).fetchone()
    return (row[0], int(row[1])) if row else ("", 0)


def save_summary(thread_key: str, summary: str, upto: int) -> None:
    _ensure_table()
    with _lock, _connect() as conn:
        conn.execute("INSERT INTO chat_summaries (thread_key, summary, upto, updated_at) VALUES (?,?,?,?) "
                     "ON CONFLICT(thread_key) DO UPDATE SET summary=excluded.summary, "
                     "upto=excluded.upto, updated_at=excluded.updated_at",
                     (thread_key, summary, upto, time.time()))
        conn.commit()


def delete_summary(thread_key: str) -> None:
    _ensure_table()
    with _lock, _connect() as conn:
        conn.execute("DELETE FROM chat_summaries WHERE thread_key=?", (thread_key,))
        conn.commit()


def unsummarized(messages: list, thread_key: str) -> tuple[str, list]:
    """→ (摘要, 摘要之后的讯息)。纪录被撤回到摘要范围内时（upto 超过长度）退回不用摘要"""
    summary, upto = get_summary(thread_key)
    if not summary or upto >= len(messages):
        return "", messages
    return summary, messages[upto:]


def _render(messages: list) -> str:
    """讯息 → 给摘要模型看的逐字稿（工具结果截短，省 token）"""
    lines = []
    for m in messages:
        text = m.content if isinstance(m.content, str) else ""
        if isinstance(m, HumanMessage):
            lines.append(f"使用者：{text}")
        elif isinstance(m, AIMessage):
            if text:
                lines.append(f"助理：{text}")
            for tc in m.tool_calls or []:
                lines.append(f"（助理呼叫工具 {tc['name']}）")
        elif isinstance(m, ToolMessage):
            lines.append(f"（工具 {m.name} 結果：{text[:300]}）")
    return "\n".join(lines)


def maybe_summarize(thread_key: str, messages: list, get_llm) -> bool:
    """未摘要的讯息太多时，把较早的部分并进摘要。在每一轮结束后呼叫（失败只写 log，不影响对话）
    get_llm：需要摘要时才呼叫，取得模型（大部分轮次不需要）"""
    summary, upto = get_summary(thread_key)
    if upto > len(messages):          # 纪录被撤回过：从头来
        summary, upto = "", 0
    if len(messages) - upto <= SUMMARY_TRIGGER:
        return False
    # 切在使用者讯息的位置，保留最近 KEEP_RECENT 则原文
    cuts = [i for i, m in enumerate(messages)
            if isinstance(m, HumanMessage) and upto < i <= len(messages) - KEEP_RECENT]
    if not cuts:
        return False
    cut = cuts[-1]
    try:
        resp = get_llm().invoke([SystemMessage(SUMMARY_PROMPT),
                           HumanMessage(f"既有摘要：\n{summary or '（無）'}\n\n接下來的對話：\n{_render(messages[upto:cut])}")])
    except Exception:  # noqa: BLE001
        logging.getLogger("uvicorn").exception("chat summary failed")
        return False
    text = (resp.content if isinstance(resp.content, str) else "").strip()
    if not text:
        return False
    save_summary(thread_key, to_display(text)[:SUMMARY_MAX_CHARS], cut)
    return True


# ---------- 跨对话：近期纪录 ----------

def cooked_recently(user_id: int, days: int = RECENT_DAYS, limit: int = 3) -> list[dict]:
    """最近做过的菜（扣库存的操作纪录；撤销的会一起消失）→ [{title, days_ago}]"""
    from app.kitchen.history import get_history
    since = time.time() - days * 86400
    out, seen = [], set()
    for row in get_history(user_id, limit=50):
        if row["action"] != "consume" or row["created_at"] < since:
            continue
        m = re.search(r"「(.+?)」", row["detail"] or "")
        if not m or m.group(1) in seen:
            continue
        seen.add(m.group(1))
        out.append({"title": to_display(m.group(1)), "days_ago": int((time.time() - row["created_at"]) // 86400)})
        if len(out) >= limit:
            break
    return out


def _ago(days: int) -> str:
    return "今天" if days == 0 else "昨天" if days == 1 else f"{days} 天前"


def recent_activity(user_id: int, current_thread: str | None = None) -> str:
    """给系统提示的「近期纪录」：最近做过的菜 + 最近其他对话的主题（有摘要就附上一句）"""
    from app.agent.chat_threads import list_threads
    lines = []
    dishes = cooked_recently(user_id)
    if dishes:
        lines.append("最近做過的菜：" + "、".join(f"{d['title']}（{_ago(d['days_ago'])}）" for d in dishes))
    since = time.time() - RECENT_DAYS * 86400
    topics = []
    for t in list_threads(user_id, limit=6):
        if t["thread_id"] == current_thread or t["updated_at"] < since:
            continue
        summary, _ = get_summary(f"u{user_id}:{t['thread_id']}")
        brief = re.sub(r"\s+", " ", summary)[:60]
        days = int((time.time() - t["updated_at"]) // 86400)
        topics.append(f"「{t['title']}」（{_ago(days)}）" + (f"：{brief}" if brief else ""))
        if len(topics) >= 3:
            break
    if topics:
        lines.append("最近其他對話：" + "；".join(topics))
    return "\n".join(lines)
