"""测试环境：独立的临时资料库 + 假 LLM（不需要 API Key、不连外网）"""
import os
import sys
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="cooking-test-"))
os.environ["APP_DB_PATH"] = str(_tmp / "app.db")
os.environ["CHAT_MEMORY_DB"] = str(_tmp / "chat_memory.db")
os.environ["RAG_AUTO_BUILD"] = "0"
os.environ["AUTH_DISABLED"] = "1"
os.environ.setdefault("WEATHER_CITY", "")  # 测试不打天气 API
# 不受本机 .env 影响（load_dotenv 不会覆盖已存在的变数）：不要邀请码、限流放宽（test_access.py 会自行调整）
os.environ["ACCESS_CODE"] = ""
# 测试绝不连真的模型（本机 .env 有 Key 时，漏掉的呼叫会卡在网路逾时好几分钟；没有 Key 就直接报错）
os.environ["CHAT_API_KEY"] = ""
for _k in ("RATE_LLM_PER_MIN", "RATE_LLM_PER_DAY", "RATE_VISION_PER_MIN", "RATE_VISION_PER_DAY"):
    os.environ[_k] = "100000"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from langchain_core.language_models.chat_models import BaseChatModel  # noqa: E402
from langchain_core.messages import AIMessage  # noqa: E402
from langchain_core.outputs import ChatGeneration, ChatResult  # noqa: E402


class ScriptedLLM(BaseChatModel):
    """按 policy(messages) 决定回覆的假模型：可回文字或 tool_calls，用来测完整的工具循环与多轮记忆"""
    policy: object
    calls: list = []
    bound: list = []       # 每次呼叫時綁定的工具名稱（測試「這一輪給了哪些工具」）

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        self.bound.append([t.name for t in tools])
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls.append(list(messages))
        msg = self.policy(messages)
        if isinstance(msg, str):
            msg = AIMessage(msg)
        return ChatResult(generations=[ChatGeneration(message=msg)])


@pytest.fixture
def scripted_llm():
    from app.agent import chat as chat_mod

    def install(policy):
        llm = ScriptedLLM(policy=policy, calls=[], bound=[])
        chat_mod.set_chat_llm(llm)
        return llm

    yield install
    chat_mod.set_chat_llm(None)


@pytest.fixture
def client():
    from fastapi.testclient import TestClient

    from app.main import app
    with TestClient(app) as c:
        c.delete("/api/fridge")
        yield c


@pytest.fixture(autouse=True)
def _no_weather(monkeypatch):
    import app.core.envtools as env
    monkeypatch.setattr(env, "get_weather", lambda *a, **k: None)
