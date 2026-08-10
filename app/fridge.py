"""冰箱库存持久化：每个用户的食材库存（JSON 存 user_profiles.fridge）

数据模型：[{"name": "西红柿", "amount": "2", "unit": "个", "added_at": 时间戳}, ...]
"""
import json
import sqlite3
import threading
import time

from app.auth import DB_PATH, _connect, _lock

FRIDGE_TTL = 14 * 24 * 3600  # 食材默认保留 14 天（超时提醒过期）


def _load_fridge_raw(user_id: int) -> list[dict]:
    with _lock, _connect() as conn:
        row = conn.execute(
            "SELECT fridge FROM user_profiles WHERE user_id = ?", (user_id,)
        ).fetchone()
    if row is None:
        return []
    try:
        items = json.loads(row["fridge"] or "[]")
        return items if isinstance(items, list) else []
    except json.JSONDecodeError:
        return []


def _save_fridge_raw(user_id: int, items: list[dict]) -> None:
    with _lock, _connect() as conn:
        conn.execute(
            "INSERT INTO user_profiles (user_id, fridge) VALUES (?, ?) "
            "ON CONFLICT(user_id) DO UPDATE SET fridge = excluded.fridge",
            (user_id, json.dumps(items, ensure_ascii=False)),
        )


def get_fridge(user_id: int) -> list[dict]:
    """读取冰箱库存（去掉过期项）"""
    now = time.time()
    items = _load_fridge_raw(user_id)
    fresh = []
    for it in items:
        if now - it.get("added_at", now) > FRIDGE_TTL:
            continue
        fresh.append(it)
    if len(fresh) != len(items):
        _save_fridge_raw(user_id, fresh)
    return fresh


def add_item(user_id: int, name: str, amount, unit: str = "g") -> list[dict]:
    """添加/更新食材（同名更新数量，否则追加）"""
    name = (name or "").strip()
    if not name:
        raise ValueError("食材名不能为空")
    items = get_fridge(user_id)
    now = time.time()
    for it in items:
        if it["name"] == name:
            it["amount"] = str(amount)
            it["unit"] = unit or it.get("unit", "g")
            it["added_at"] = now
            _save_fridge_raw(user_id, items)
            return items
    items.append({"name": name, "amount": str(amount), "unit": unit or "g", "added_at": now})
    _save_fridge_raw(user_id, items)
    return items


def remove_item(user_id: int, name: str) -> list[dict]:
    """删除食材"""
    items = [it for it in get_fridge(user_id) if it["name"] != name]
    _save_fridge_raw(user_id, items)
    return items


def clear(user_id: int) -> None:
    _save_fridge_raw(user_id, [])


def merge_available(user_id: int, available: list[dict]) -> list[dict]:
    """把新食材合并进冰箱：同名数量相加（同单位），不同单位取新值"""
    items = get_fridge(user_id)
    now = time.time()
    for a in available:
        name = (a.get("name") or "").strip()
        if not name:
            continue
        amount = str(a.get("amount") or "1")
        unit = str(a.get("unit") or "g")
        found = False
        for it in items:
            if it["name"] == name:
                if it.get("unit") == unit:
                    try:
                        it["amount"] = str(float(it["amount"]) + float(amount))
                    except (TypeError, ValueError):
                        it["amount"] = amount
                else:
                    it["amount"] = amount
                    it["unit"] = unit
                it["added_at"] = now
                found = True
                break
        if not found:
            items.append({"name": name, "amount": amount, "unit": unit, "added_at": now})
    _save_fridge_raw(user_id, items)
    return items
