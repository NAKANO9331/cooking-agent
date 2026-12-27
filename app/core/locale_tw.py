"""台灣在地化邊界層：內部資料（簡體標準名）⇄ 台灣繁體用語

設計：菜譜/營養/價格/向量索引等資料一律維持簡體標準名，不重建；
只在 API 邊界做轉換——
- 進來（to_internal）：繁體 → 簡體，台灣用語 → 內部標準名（馬鈴薯→土豆、絞肉→肉末）
- 出去（to_display）：簡體 → 台灣繁體（OpenCC s2twp），再把內部用語換成台灣用語

食材用語（FOOD_PAIRS）雙向對應，保證「顯示名再送回來」能還原成同一個內部名
（例如刪除冰箱裡顯示為「馬鈴薯」的食材，後端拿到的是「土豆」）。
介面用語（UI_TERMS）只做輸出方向。
"""
import json
import re
from functools import lru_cache

from opencc import OpenCC

_s2tw = OpenCC("s2twp")
_tw2s = OpenCC("tw2sp")
_CJK = re.compile(r"[㐀-鿿]")

# (內部名經 s2twp 後的繁體形, 台灣用語)。同一行左右互為對應；左右相同 = 保護詞，避免被短詞誤換
FOOD_PAIRS = [
    ("西紅柿", "番茄"), ("聖女果", "小番茄"),
    ("土豆", "馬鈴薯"), ("洋芋", "馬鈴薯"),
    ("捲心菜", "高麗菜"), ("卷心菜", "高麗菜"), ("圓白菜", "高麗菜"), ("包菜", "高麗菜"),
    ("西蘭花", "綠花椰菜"), ("上海青", "青江菜"),
    ("紅薯葉", "地瓜葉"), ("紅薯", "地瓜"),
    ("胡蘿蔔", "紅蘿蔔"),
    ("黃瓜", "小黃瓜"), ("小黃瓜", "小黃瓜"),
    ("菠蘿", "鳳梨"), ("獼猴桃", "奇異果"),
    ("三文魚", "鮭魚"), ("羅非魚", "吳郭魚"),
    ("豬肉末", "豬絞肉"), ("牛肉末", "牛絞肉"), ("肉末", "絞肉"), ("肉餡", "絞肉"),
    ("粉絲", "冬粉"), ("豆腐乾", "豆干"),
    ("生抽", "醬油"), ("料酒", "米酒"), ("色拉油", "沙拉油"),
    ("雞精", "雞粉"), ("沙拉醬", "美乃滋"), ("番茄醬", "番茄醬"),
    ("玉米澱粉", "玉米粉"), ("紅薯澱粉", "地瓜粉"), ("土豆澱粉", "馬鈴薯澱粉"),
    ("水澱粉", "太白粉水"), ("濕澱粉", "太白粉水"), ("澱粉", "太白粉"), ("生粉", "太白粉"),
    ("淡奶油", "鮮奶油"), ("黃油", "奶油"),
    ("酸奶", "優格"), ("奶酪", "起司"), ("乳酪", "起司"),
    ("燃氣灶", "瓦斯爐"), ("電飯煲", "電子鍋"), ("電飯鍋", "電子鍋"),
    ("高壓鍋", "壓力鍋"), ("空氣炸鍋", "氣炸鍋"),
    ("南豆腐", "嫩豆腐"), ("北豆腐", "板豆腐"), ("裡脊", "里肌"), ("芝士", "起司"),
    ("番茄沙司", "番茄醬"), ("擀麵杖", "擀麵棍"),
    # OpenCC 在烹饪语境的误转修正（「干→幹」已由 _fix_gan 先改成「乾」）
    ("豆腐乾", "豆干"), ("香乾", "豆干"), ("蛋乾", "蛋干"), ("茶乾", "茶干"), ("乾貝", "干貝"),
    ("面片", "麵片"), ("面團", "麵糰"), ("面絮", "麵絮"), ("面頭", "麵頭"), ("面食", "麵食"),
    ("壓面機", "壓麵機"), ("揉面", "揉麵"), ("醒面", "醒麵"), ("和面", "和麵"), ("擀面", "擀麵"),
]

# s2twp 常把烹饪里的「干」(乾燥) 转成「幹」：擠幹、控幹、幹辣椒…；料理文字里几乎都该是「乾」
_GAN_RE = re.compile(r"幹(?![嘛麼什活部練線道勁事掉架])")


def _fix_gan(t: str) -> str:
    return _GAN_RE.sub("乾", t)

# 只做輸出方向的介面/生活用語
UI_TERMS = [
    ("外賣", "外送"), ("菜市場", "傳統市場"), ("菜市", "市場"), ("超市", "超市"),
    ("微信", "LINE"), ("備忘錄", "備忘錄"), ("視頻", "影片"),
    ("菜譜", "食譜"), ("識別", "辨識"), ("優化", "最佳化"), ("質量", "品質"),
    ("元/斤", "元/台斤"), ("元/份", "元/份"),
]

# 台灣口語 → 內部標準名（只做輸入方向，補 nutrition.ALIASES 沒收的詞）
TW_INPUT_ALIASES = {
    "高丽菜": "卷心菜", "青江菜": "上海青", "太白粉": "淀粉", "地瓜粉": "淀粉",
    "起司": "奶酪", "鲑鱼": "三文鱼", "透抽": "鱿鱼", "小卷": "鱿鱼", "花枝": "墨鱼",
    "小黄瓜": "黄瓜", "冬粉": "粉丝", "白饭": "米饭", "文蛤": "蛤蜊", "蚵仔": "生蚝",
    "牡蛎": "生蚝", "吴郭鱼": "罗非鱼", "台湾鲷": "罗非鱼", "沙拉油": "色拉油",
    "地瓜叶": "红薯叶", "番薯叶": "红薯叶", "鸿喜菇": "蟹味菇", "梅花肉": "猪肉",
    "鲜奶": "牛奶", "大陆妹": "生菜", "山苦瓜": "苦瓜", "绿竹笋": "竹笋", "黑糖": "红糖",
    "绞肉": "肉末", "猪绞肉": "肉末", "绿花椰菜": "西兰花", "青花菜": "西兰花",
    "白花椰菜": "花菜", "奶油": "黄油", "鲜奶油": "淡奶油", "鸡粉": "鸡精",
    "小番茄": "圣女果", "奇异果": "猕猴桃",
    # 大陆同义词统一（菜谱里混用，原别名表没串起来）
    "圆白菜": "卷心菜", "包菜": "卷心菜", "甘蓝": "卷心菜", "洋白菜": "卷心菜", "结球甘蓝": "卷心菜",
}

# 廚房設備：台灣說法 → 菜譜裡的設備名
APPLIANCE_ALIASES = {
    "瓦斯炉": "燃气灶", "电磁炉": "燃气灶", "卡式炉": "燃气灶", "炉子": "燃气灶",
    "电锅": "电饭煲", "电子锅": "电饭煲", "大同电锅": "电饭煲", "电饭锅": "电饭煲",
    "气炸锅": "空气炸锅", "压力锅": "高压锅", "快锅": "高压锅",
    "炒菜锅": "炒锅", "中华炒锅": "炒锅", "不粘锅": "平底锅", "不沾锅": "平底锅",
    "蒸笼": "蒸锅", "烤炉": "烤箱", "小烤箱": "烤箱",
}


def _build_pattern(keys):
    keys = sorted(set(keys), key=len, reverse=True)  # 長詞優先，單次掃描不會重複替換
    return re.compile("|".join(re.escape(k) for k in keys))


_OUT_MAP = {k: v for k, v in FOOD_PAIRS + UI_TERMS}
_OUT_RE = _build_pattern(_OUT_MAP)

# 輸入方向：台灣用語（簡體形）→ 內部名。同一個台灣詞對應多個內部名時取第一個出現的
_IN_MAP: dict[str, str] = {}
for _internal_tw, _display in FOOD_PAIRS:
    _key = _tw2s.convert(_display)
    _IN_MAP.setdefault(_key, _tw2s.convert(_internal_tw))
_IN_RE = _build_pattern(_IN_MAP)


def has_cjk(s: str) -> bool:
    return bool(_CJK.search(s or ""))


@lru_cache(maxsize=20000)
def to_display(text: str) -> str:
    """內部文字 → 台灣繁體用語（輸出用）"""
    if not text or not has_cjk(text):
        return text
    t = _fix_gan(_s2tw.convert(text))
    return _OUT_RE.sub(lambda m: _OUT_MAP[m.group(0)], t)


@lru_cache(maxsize=20000)
def to_internal(text: str) -> str:
    """使用者/前端文字 → 內部簡體用語（輸入用）"""
    if not text or not has_cjk(text):
        return text
    s = _tw2s.convert(text)
    return _IN_RE.sub(lambda m: _IN_MAP[m.group(0)], s)


def normalize_appliance(name: str) -> str:
    s = to_internal((name or "").strip())
    return APPLIANCE_ALIASES.get(s, s)


def convert(obj, fn):
    """遞迴轉換 JSON 結構裡所有含中文的字串值（key 不動）"""
    if isinstance(obj, str):
        return fn(obj) if has_cjk(obj) else obj
    if isinstance(obj, list):
        return [convert(x, fn) for x in obj]
    if isinstance(obj, dict):
        return {k: convert(v, fn) for k, v in obj.items()}
    return obj


def display_json(obj) -> str:
    """給 LLM 看的工具結果：轉成台灣用語的精簡 JSON"""
    return json.dumps(convert(obj, to_display), ensure_ascii=False, separators=(",", ":"))


# ---------- ASGI 中介層 ----------

class TaiwanLocaleMiddleware:
    """所有 /api 請求：JSON body 與 query string 轉內部用語；JSON 回應轉台灣用語。

    skip_request_paths：請求內容保留原文的路徑（對話訊息直接交給 LLM 理解，由工具層自行正規化）
    """

    def __init__(self, app, skip_request_paths: tuple[str, ...] = ()):
        self.app = app
        self.skip_request_paths = skip_request_paths

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api"):
            await self.app(scope, receive, send)
            return

        convert_request = not scope["path"].startswith(self.skip_request_paths)
        if convert_request and scope.get("query_string"):
            from urllib.parse import parse_qsl, urlencode
            pairs = parse_qsl(scope["query_string"].decode("latin-1"), keep_blank_values=True)
            scope = dict(scope)
            scope["query_string"] = urlencode([(k, to_internal(v)) for k, v in pairs]).encode("latin-1")

        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        is_json_req = b"application/json" in headers.get(b"content-type", b"")
        if convert_request and is_json_req and scope["method"] in ("POST", "PUT", "PATCH", "DELETE"):
            body = b""
            more = True
            while more:
                msg = await receive()
                body += msg.get("body", b"")
                more = msg.get("more_body", False)
            try:
                body = json.dumps(convert(json.loads(body), to_internal), ensure_ascii=False).encode("utf-8")
            except (ValueError, UnicodeDecodeError):
                pass  # 非法 JSON 原樣交給 FastAPI 回 422
            sent = False

            async def receive():  # noqa: F811 — 重放轉換後的 body
                nonlocal sent
                if not sent:
                    sent = True
                    return {"type": "http.request", "body": body, "more_body": False}
                return {"type": "http.disconnect"}

        start_msg = {}
        chunks: list[bytes] = []
        passthrough = False   # 串流回應（SSE）：逐段直接送出，由端點自己轉用語（見 chat.chat_stream）

        async def send_wrapper(message):
            nonlocal start_msg, passthrough
            if message["type"] == "http.response.start":
                ctype = next((v for k, v in message.get("headers", []) if k.lower() == b"content-type"), b"")
                if b"text/event-stream" in ctype:
                    passthrough = True
                    await send(message)
                    return
                start_msg = message
                return
            if passthrough:
                await send(message)
                return
            if message["type"] == "http.response.body":
                chunks.append(message.get("body", b""))
                if message.get("more_body"):
                    return
                body = b"".join(chunks)
                hdrs = [(k, v) for k, v in start_msg.get("headers", [])]
                ctype = next((v for k, v in hdrs if k.lower() == b"content-type"), b"")
                if b"application/json" in ctype and body:
                    try:
                        body = json.dumps(convert(json.loads(body), to_display),
                                          ensure_ascii=False).encode("utf-8")
                    except (ValueError, UnicodeDecodeError):
                        pass
                    hdrs = [(k, v) for k, v in hdrs if k.lower() != b"content-length"]
                    hdrs.append((b"content-length", str(len(body)).encode()))
                await send({**start_msg, "headers": hdrs})
                await send({"type": "http.response.body", "body": body, "more_body": False})
                return
            await send(message)

        await self.app(scope, receive, send_wrapper)
