# Interface : construite puis jetée, seul le résultat statique est conservé.
FROM node:24-slim AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /bin/uv
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH=/app/.venv/bin:$PATH STATIC_DIR=/app/ui TRUST_PROXY=true
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --frozen --no-dev --no-cache
COPY backend/nlk ./nlk
COPY backend/migrations ./migrations
COPY --from=ui /ui/out ./ui
RUN useradd --system --no-create-home nlk
USER nlk
EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn nlk.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
