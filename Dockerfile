FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev
COPY data ./data
ENV PATH="/app/.venv/bin:$PATH"
CMD ["sh", "-c", "uvicorn billcheck.app:app --host 0.0.0.0 --port ${PORT:-8080}"]
