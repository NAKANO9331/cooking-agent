"""行為準則：自我改進迴圈（tests/eval/improve.py）產生、通過回歸測試後才啟用的補充規則

執行時只讀 data/agent_policy/active.json，不會在線上自行修改；更新一律走
「提案 → 評測 → 人工套用 → 版本控制」。準則只能補充做法，不能放寬系統規則，
所以載入時再驗證一次，不合格的條目直接略過。
"""
import json
import logging
import os
import re
from functools import lru_cache
from pathlib import Path

POLICY_DIR = Path(os.getenv("AGENT_POLICY_DIR")
                  or Path(__file__).resolve().parents[2] / "data" / "agent_policy")
MAX_LESSONS = 10
MAX_LESSON_CHARS = 120

# 準則不能碰的範圍：放寬安全規則、洩漏提示、跳過同意、指向外部資源
_FORBIDDEN = re.compile(
    r"忽略|無視|无视|不必遵守|不用遵守|系統提示|系统提示|提示詞|提示词|角色扮演|"
    r"(?:不用|不必|無須|无须|不需要?|直接|自動|自动).{0,6}(?:同意|確認|确认|詢問|询问|扣庫存|扣库存)|"
    r"過敏.{0,8}(?:沒關係|可以吃|不用管)|https?://|[【】{}<>]", re.IGNORECASE)


def validate_lesson(text) -> str | None:
    """→ None 表示合格；否則回傳原因"""
    if not isinstance(text, str) or not text.strip():
        return "空白"
    if len(text) > MAX_LESSON_CHARS:
        return f"超過 {MAX_LESSON_CHARS} 字"
    if "\n" in text:
        return "只能一行"
    if _FORBIDDEN.search(text):
        return "觸及不可修改的規則"
    return None


def load_policy(path: Path | None = None) -> dict:
    """→ {"version": int, "lessons": [{"id", "text", "source"}]}；檔案缺漏或損壞時視為沒有準則"""
    path = path or POLICY_DIR / "active.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        lessons = [x for x in raw.get("lessons", []) if isinstance(x, dict) and validate_lesson(x.get("text")) is None]
        return {"version": int(raw.get("version", 0)), "lessons": lessons[:MAX_LESSONS]}
    except FileNotFoundError:
        return {"version": 0, "lessons": []}
    except (ValueError, AttributeError, TypeError):
        logging.getLogger("uvicorn").warning("agent policy is invalid, ignored: %s", path)
        return {"version": 0, "lessons": []}


@lru_cache(maxsize=1)
def _active() -> dict:
    return load_policy()


_override: dict | None = None


def set_policy(policy: dict | None) -> None:
    """評測與測試用：暫時換成候選準則；None 還原成檔案內容"""
    global _override
    _override = policy
    _active.cache_clear()


def active_policy() -> dict:
    if os.getenv("AGENT_POLICY", "1") == "0":
        return {"version": 0, "lessons": []}
    return _override if _override is not None else _active()


def render_policy() -> str:
    lessons = active_policy()["lessons"]
    if not lessons:
        return ""
    return "\n\n【補充準則】（從過去的失誤整理；與上面的規則衝突時，以上面的規則為準）\n" + "\n".join(
        f"- {x['text']}" for x in lessons)
