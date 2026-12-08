# Vercel 入口：所有请求（rewrites 见 vercel.json）都交给 FastAPI app
from app.main import app  # noqa: F401
