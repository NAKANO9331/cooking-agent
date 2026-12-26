FROM node:22-slim AS frontend
WORKDIR /build/frontend-app
COPY frontend-app/package.json frontend-app/package-lock.json ./
RUN npm ci
COPY frontend-app/ ./
RUN npm run build

FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HF_ENDPOINT=https://hf-mirror.com \
    HF_HUB_DISABLE_XET=1
WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ ./app/
COPY data/recipes/ ./data/recipes/
COPY data/kitchen_knowledge/ ./data/kitchen_knowledge/
COPY data/nutrition/ ./data/nutrition/
COPY data/models/ ./data/models/
COPY data/agent_policy/ ./data/agent_policy/
COPY data/shelf_life.json data/substitutions.json ./data/
COPY --from=frontend /build/frontend-app/dist/ ./frontend-app/dist/
RUN python -c "from app.rag import build_index; print(build_index())"
EXPOSE 8080
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
