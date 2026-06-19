# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:python3.11-bookworm-slim

ENV PYTHONUNBUFFERED=1 UV_LINK_MODE=copy
WORKDIR /app

COPY pyproject.toml ./
RUN uv sync --no-dev

COPY app ./app

EXPOSE 9100
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "9100"]
