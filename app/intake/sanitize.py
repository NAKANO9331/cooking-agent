"""食材数据清洗管道（对齐代码修复.txt 方案①）

解决痛点：
- OCR/用户输入里的 ???? 乱码字符进入食材名
- 单位乱拼接（"一一把"、"g克"、"个只"）
- 数量非数字（"半块"/"若干"→ 保留原文供模糊匹配，数字才转 float）
"""
import re

_INVALID_CHARS = re.compile(r"[^\u4e00-\u9fa5a-zA-Z0-9（）()·]")
_CHINESE_NUM = re.compile(r"[一二三四五六七八九十两半]")


def sanitize_ingredient(name: str, amount: object = "", unit: str = "") -> tuple[str, object, str]:
    """清洗单个食材：返回 (clean_name, clean_amount, clean_unit)

    - name: 过滤乱码，只保留中文/字母/数字/括号
    - unit: 规范化 g/克→g、ml/毫升→ml、个/只→个，其余去中文数字残留
    - amount: 纯数字转 float；"半块/一点/若干"等模糊量词原样保留（amount 非纯数字时不转）
    """
    clean_name = _INVALID_CHARS.sub("", str(name or "")).strip()
    if not clean_name:
        clean_name = "未知食材"

    clean_unit = str(unit or "").strip()
    if not clean_unit:
        # 单位缺失时从 amount 尾部猜测（"3个" → 3 + 个）
        amt_str = str(amount or "").strip()
        m = re.match(r"^([\d.]+)\s*(.*)$", amt_str)
        if m and m.group(2):
            amount, clean_unit = m.group(1), m.group(2)
    _scale = 1
    if "千克" in clean_unit or clean_unit.lower() == "kg":
        _scale = 1000
        clean_unit = "g"
    elif "升" in clean_unit or clean_unit.lower() == "l":
        _scale = 1000
        clean_unit = "ml"
    elif "g" in clean_unit or "克" in clean_unit:
        clean_unit = "g"
    elif "ml" in clean_unit or "毫升" in clean_unit:
        clean_unit = "ml"
    elif "个" in clean_unit or "只" in clean_unit or "個" in clean_unit:
        clean_unit = "个"
    elif clean_unit in ("颗", "顆"):
        clean_unit = "颗"
    elif "斤" in clean_unit:
        clean_unit = "斤"
    elif "根" in clean_unit:
        clean_unit = "根"
    elif "瓣" in clean_unit:
        clean_unit = "瓣"
    elif "把" in clean_unit:
        clean_unit = "把"
    elif "片" in clean_unit:
        clean_unit = "片"
    elif "块" in clean_unit:
        clean_unit = "块"
    else:
        clean_unit = _CHINESE_NUM.sub("", clean_unit)
        if not clean_unit:
            clean_unit = "份"

    # 数量清洗：纯数字→float；否则保留原文（模糊量词）
    amt_str = str(amount or "").strip()
    if re.fullmatch(r"[\d.]+\s*", amt_str):
        try:
            clean_amount = round(float(amt_str), 1) * _scale
        except ValueError:
            clean_amount = amt_str
    else:
        clean_amount = amt_str

    return clean_name, clean_amount, clean_unit


def sanitize_parsed(parsed: dict) -> dict:
    """清洗 LLM 解析结果（available 数组逐项清洗 + 字段兜底）"""
    out = dict(parsed or {})
    cleaned = []
    for i in (parsed or {}).get("available", []):
        name, amount, unit = sanitize_ingredient(
            i.get("name", ""), i.get("amount", ""), i.get("unit", ""))
        if name == "未知食材" and not str(i.get("name", "")).strip():
            continue
        cleaned.append({"name": name, "amount": amount, "unit": unit})
    out["available"] = cleaned
    out["seasonings"] = [str(s).strip() for s in (parsed or {}).get("seasonings", []) if str(s).strip()]
    from app.core.locale_tw import normalize_appliance
    out["appliances"] = [normalize_appliance(str(a)) for a in (parsed or {}).get("appliances", []) if str(a).strip()]
    out["restrictions"] = [str(r).strip() for r in (parsed or {}).get("restrictions", []) if str(r).strip()]
    return out
