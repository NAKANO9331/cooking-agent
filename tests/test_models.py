"""多供應商：設定解析、金鑰不外流、回覆是區塊清單時也讀得到文字"""
import pytest
from langchain_core.messages import AIMessage

from app.core import models


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    for name in ("CHAT_MODEL", "CHAT_API_KEY", "CHAT_BASE_URL", "OPENAI_API_KEY", "OPENAI_BASE_URL", "DEEPSEEK_API_KEY", "VISION_MODEL", "VISION_API_KEY"):
        monkeypatch.delenv(name, raising=False)


def test_split_keeps_unknown_prefix():
    assert models.split("openai:gpt-6-luna") == ("openai", "gpt-6-luna")
    assert models.split("qwen3:8b") == ("", "qwen3:8b") and models.split("deepseek-chat") == ("", "deepseek-chat")


def test_openai_reasoning_model_uses_responses_without_temperature(monkeypatch):
    monkeypatch.setenv("CHAT_MODEL", "openai:gpt-6-luna")
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    llm = models.make_chat(0.4, 2000)
    assert llm.use_responses_api is True and llm.temperature is None and llm.reasoning == {"effort": "low"}
    monkeypatch.setenv("CHAT_MODEL", "openai:gpt-4.1-mini")
    llm = models.make_chat(0.4, 2000)
    assert llm.temperature == 0.4 and not llm.reasoning


def test_key_never_goes_to_another_provider(monkeypatch):
    monkeypatch.setenv("CHAT_MODEL", "openai:gpt-6-luna")
    monkeypatch.setenv("CHAT_API_KEY", "deepseek-key")
    assert not models.chat_ready()
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        models.make_chat(0.4, 2000)


def test_legacy_settings_still_work(monkeypatch):
    monkeypatch.setenv("CHAT_API_KEY", "k")
    monkeypatch.setenv("CHAT_BASE_URL", "http://example.test/v1")
    llm = models.make_chat(0.4, 2000)
    assert models.chat_ready() and llm.openai_api_base == "http://example.test/v1" and llm.model_name == "deepseek-chat"


def test_vision_drops_vendor_only_parameters(monkeypatch):
    assert "thinking" in models.vision_request()[2]
    monkeypatch.setenv("VISION_MODEL", "openai:gpt-6-luna")
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    url, key, extra = models.vision_request()
    assert "openai.com" in url and key == "k" and not {"thinking", "temperature"} & extra.keys()


def test_block_content_is_readable_everywhere():
    from app.agent import chat, guard, verifier
    from langchain_core.messages import HumanMessage
    blocks = AIMessage([{"type": "reasoning", "summary": []}, {"type": "text", "text": "番茄炒蛋"}])
    assert guard._text(blocks) == "番茄炒蛋"
    out = chat._finish_turn({"messages": [HumanMessage("推薦"), blocks]}, [])
    assert out["reply"] == "番茄炒蛋"
    assert not any("空" in str(i) for i in verifier.find_issues([HumanMessage("推薦"), blocks]))


def test_cut_off_reply_is_flagged_and_partial_tool_call_not_executed(monkeypatch):
    from langchain_core.messages import HumanMessage
    from app.agent import chat
    half = {"model_provider": "openai"}
    assert models.cut_off(AIMessage("半句", response_metadata=half))
    assert models.cut_off(AIMessage("半句", response_metadata={"status": "incomplete"}))
    assert not models.cut_off(AIMessage("好", response_metadata={**half, "finish_reason": "stop"})) and not models.cut_off(AIMessage("好"))

    class Fake:
        def __init__(self, message): self.message = message
        def bind_tools(self, tools): return self
        def invoke(self, *a, **k): return self.message
    node = lambda m: (monkeypatch.setattr(chat, "get_chat_llm", lambda: Fake(m)), chat._agent_node({"messages": [HumanMessage("加兩顆蛋")]}, {}))[1]
    assert "沒有說完" in node(AIMessage("半句", response_metadata=half))["messages"][0].text
    call = {"name": "update_fridge", "args": {"add": []}, "id": "1"}
    with pytest.raises(RuntimeError, match="cut off"):
        node(AIMessage("", tool_calls=[call], response_metadata=half))
