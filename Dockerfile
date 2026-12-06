FROM python:3.13-slim

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

COPY pyproject.toml uv.lock .python-version ./

RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY config.toml ./config.toml

ENV PATH="/app/.venv/bin:$PATH" \
    DATA_DIR=/app/data \
    QDRANT_PATH=/app/qdrant_db \
    HISTORY_DIR=/app/history \
    PORT=8000

EXPOSE 8000

CMD ["sh", "-c", "uvicorn src.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
