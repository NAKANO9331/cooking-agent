"""使用者长期偏好（对话机器人的长期记忆）：忌口 / 不吃辣 / 家庭人数 / 厨具 / 我喜欢吃 / 我不喜欢吃

存在 user_profiles 表（restrictions 存 JSON 数组，其余存 preferences JSON）。
对话的短期记忆由 LangGraph checkpointer 负责；这里是跨对话都有效的偏好。
忌口是硬性排除（过敏）；喜欢/不喜欢是口味，推荐时加减分（规则见 app/recommend/recipes.py 的 taste_score）。
"""
import json

from app.core.auth import _connect, _lock, init_db

MAX_TASTES = 30       # 每个清单最多几项（每轮都会带进系统提示，别无限长）
MAX_TASTE_LEN = 20


def _clean_tastes(items) -> list[str]:
    out: list[str] = []
    for t in items or []:
        t = str(t).strip()[:MAX_TASTE_LEN]
        if t and t not in out:
            out.append(t)
    return out[:MAX_TASTES]


def get_profile(user_id: int) -> dict:
    init_db()
    with _lock, _connect() as conn:
        row = conn.execute("SELECT restrictions, preferences FROM user_profiles WHERE user_id = ?",
                           (user_id,)).fetchone()
    if row is None:
        return {"restrictions": [], "no_spicy": False, "household_size": None, "appliances": [],
                "likes": [], "dislikes": []}
    prefs = json.loads(row[1] or "{}")
    return {
        "restrictions": json.loads(row[0] or "[]"),
        "no_spicy": bool(prefs.get("no_spicy", False)),
        "household_size": prefs.get("household_size"),
        "appliances": prefs.get("appliances", []),
        "likes": prefs.get("likes", []),
        "dislikes": prefs.get("dislikes", []),
    }


def update_profile(user_id: int, add_restrictions: list[str] | None = None,
                   remove_restrictions: list[str] | None = None, no_spicy: bool | None = None,
                   household_size: int | None = None, appliances: list[str] | None = None,
                   likes: list[str] | None = None, dislikes: list[str] | None = None) -> dict:
    """likes / dislikes 传完整清单（覆盖）；同一项不会同时在两边（以 dislikes 为准）"""
    p = get_profile(user_id)
    restr = [r for r in p["restrictions"] if r not in set(remove_restrictions or [])]
    restr += [r for r in (add_restrictions or []) if r and r not in restr]
    new_dislikes = _clean_tastes(p["dislikes"] if dislikes is None else dislikes)
    new_likes = [t for t in _clean_tastes(p["likes"] if likes is None else likes) if t not in new_dislikes]
    prefs = {
        "no_spicy": p["no_spicy"] if no_spicy is None else bool(no_spicy),
        "household_size": p["household_size"] if household_size is None else int(household_size),
        "appliances": p["appliances"] if appliances is None else appliances,
        "likes": new_likes,
        "dislikes": new_dislikes,
    }
    with _lock, _connect() as conn:
        conn.execute(
            "INSERT INTO user_profiles (user_id, restrictions, preferences) VALUES (?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET restrictions = excluded.restrictions, "
            "preferences = excluded.preferences",
            (user_id, json.dumps(restr, ensure_ascii=False), json.dumps(prefs, ensure_ascii=False)))
    return {"restrictions": restr, **prefs}


def adjust_tastes(user_id: int, like: list[str] | None = None, dislike: list[str] | None = None,
                  remove: list[str] | None = None) -> dict:
    """对话用：新增喜欢/不喜欢、取消标注（新加到一边会从另一边移除）"""
    p = get_profile(user_id)
    like, dislike = _clean_tastes(like), _clean_tastes(dislike)
    drop = set(_clean_tastes(remove))
    likes = [t for t in p["likes"] if t not in drop and t not in dislike] + like
    dislikes = [t for t in p["dislikes"] if t not in drop and t not in like] + dislike
    return update_profile(user_id, likes=likes, dislikes=dislikes)
