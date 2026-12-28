# syntax=docker/dockerfile:1
# Build from the repo root:  docker build -f mcp-server/Dockerfile .
FROM ghcr.io/astral-sh/uv:0.14.0 AS uv

FROM python:3.15-slim-trixie AS builder
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/app/.venv
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /src
COPY pyproject.toml uv.lock ./
COPY api/pyproject.toml api/
COPY worker/pyproject.toml worker/
COPY mcp-server/pyproject.toml mcp-server/
COPY eval/pyproject.toml eval/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-workspace --package kaghaz-mcp
COPY mcp-server/src mcp-server/src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable --package kaghaz-mcp

FROM python:3.15-slim-trixie
ENV PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:$PATH"
RUN useradd --system --uid 10002 --home-dir /app --shell /usr/sbin/nologin mcp
COPY --from=builder --chown=mcp:mcp /app/.venv /app/.venv
USER mcp
ENTRYPOINT ["kaghaz-mcp"]
