"""给 _call 加每线程独立 LLM 实例（排除共享实例并发问题）"""
p = "scripts/structurize.py"
t = open(p, encoding="utf-8").read()

old = '''    def _call(batch_text: str):
        """LLM 调用 + 失败重试（OCR 交错文本首次可能输出非 JSON）"""
        human = f"【菜谱文本】\\n{batch_text}"'''

new = '''    def _make_llm():
        from langchain_openai import ChatOpenAI
        import os as _os
        from dotenv import load_dotenv as _load
        _load(ROOT / ".env")
        return ChatOpenAI(
            model=_os.getenv("CHAT_MODEL", "deepseek-chat"),
            api_key=_os.getenv("CHAT_API_KEY", ""),
            base_url=_os.getenv("CHAT_BASE_URL", "https://api.deepseek.com/v1"),
            temperature=0.2,
            max_tokens=8000,
            timeout=180,
        )

    def _call(batch_text: str):
        """LLM 调用 + 失败重试（每线程独立实例，避免并发共享问题）"""
        llm_local = _make_llm()
        human = f"【菜谱文本】\\n{batch_text}"'''

if old in t:
    t = t.replace(old, new)
    open(p, "w", encoding="utf-8", newline="\n").write(t)
    print("_call 已改为每线程独立 LLM")
else:
    print("未找到")
