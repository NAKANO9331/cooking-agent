"""模型供應商設定：用「供應商:模型」切換，例如 openai:gpt-6-luna。

CHAT_MODEL      對話模型；沒有供應商前綴時沿用舊設定（CHAT_API_KEY + CHAT_BASE_URL，任何 OpenAI 相容服務）
VISION_MODEL    照片辨識；同樣的寫法，沒有前綴時沿用 VISION_API_KEY + VISION_BASE_URL
CHAT_REASONING  推理強度（none／low／medium／high），只用於推理機型，預設 low

金鑰只從各供應商自己的環境變數讀取，不會把某一家的金鑰送到另一家。
不同供應商的回覆格式不同（字串，或文字與推理混合的區塊清單），讀文字一律用 message.text，不要用 message.content。
"""
import os
import re

KEYS = {
    "openai": ("OPENAI_API_KEY",),
    "google": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "deepseek": ("DEEPSEEK_API_KEY",),
}
DEEPSEEK_URL = "https://api.deepseek.com/v1"
_REASONING = re.compile(r"gpt-[5-9]|o\d")


def split(value: str) -> tuple[str, str]:
    """「供應商:模型」→ (供應商, 模型)；沒有認得的前綴時供應商為空字串（模型名稱本身可能含冒號）"""
    head, sep, tail = value.partition(":")
    return (head, tail) if sep and head in KEYS else ("", value)


def _key(provider: str, legacy: str) -> str:
    return next((v for name in KEYS.get(provider, (legacy,)) if (v := os.getenv(name, "").strip())), "")


def chat_spec() -> tuple[str, str]:
    return split(os.getenv("CHAT_MODEL", "").strip() or "deepseek-chat")


def chat_ready() -> bool:
    return bool(_key(chat_spec()[0], "CHAT_API_KEY"))


def make_chat(temperature: float, max_tokens: int):
    provider, model = chat_spec()
    key = _key(provider, "CHAT_API_KEY")
    if not key:
        raise RuntimeError(f"{' 或 '.join(KEYS.get(provider, ('CHAT_API_KEY',)))} is not set (.env)")   # 只進 log；介面顯示通用訊息
    common = {"model": model, "api_key": key, "timeout": 60, "max_tokens": max_tokens}
    if provider == "google":
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI
        except ImportError as e:
            raise RuntimeError("請先安裝 langchain-google-genai（requirements-providers.txt）") from e
        return ChatGoogleGenerativeAI(**common)      # 新機型多半限制取樣參數，用供應商預設值
    from langchain_openai import ChatOpenAI
    if provider == "openai":
        if _REASONING.match(model):
            # 推理機型：工具呼叫要走 Responses API，而且不接受 temperature；推理也會用掉輸出額度，所以上限加倍
            return ChatOpenAI(**{**common, "max_tokens": max_tokens * 2}, use_responses_api=True,
                              reasoning={"effort": os.getenv("CHAT_REASONING", "low")})
        return ChatOpenAI(**common, temperature=temperature)
    url = DEEPSEEK_URL if provider == "deepseek" else os.getenv("CHAT_BASE_URL", DEEPSEEK_URL)
    return ChatOpenAI(**common, temperature=temperature, base_url=url)


def vision_request() -> tuple[str, str, dict]:
    """→ (網址, 金鑰, 該供應商需要的額外參數)。都使用 OpenAI 相容的 chat completions 格式"""
    provider, model = split(os.getenv("VISION_MODEL", "").strip() or "glm-4.6v")
    key = _key(provider, "VISION_API_KEY")
    if provider == "openai":
        extra = {"reasoning_effort": "low"} if _REASONING.match(model) else {"temperature": 0.1}
        return os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1"), key, {"model": model, **extra}
    if provider == "google":
        return "https://generativelanguage.googleapis.com/v1beta/openai", key, {"model": model}
    if provider:
        raise RuntimeError(f"照片辨識不支援 {provider}")
    return (os.getenv("VISION_BASE_URL", "https://open.bigmodel.cn/api/paas/v4"), key,
            {"model": model, "temperature": 0.1, "thinking": {"type": os.getenv("VISION_THINKING", "disabled")}})


def vision_ready() -> bool:
    try:
        return bool(vision_request()[1])
    except RuntimeError:
        return False


def cut_off(message) -> bool:
    """回覆是否中途斷掉（撞到輸出上限，或串流沒收到結束訊號）。套件不會為此報錯，要自己檢查"""
    meta = getattr(message, "response_metadata", None) or {}
    reason = meta.get("finish_reason") or meta.get("stop_reason") or meta.get("status")
    if str(reason).lower() in ("length", "max_tokens", "incomplete", "max_output_tokens"):
        return True
    return reason is None and meta.get("model_provider") == "openai"
