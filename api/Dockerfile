# syntax=docker/dockerfile:1
# Build from the repo root:  docker build -f api/Dockerfile --target api .
# One venv (kaghaz-worker pulls in kaghaz-api) shared by the `api` and `worker` targets.

FROM ghcr.io/astral-sh/uv:0.14.0 AS uv

FROM python:3.15-slim-trixie AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv

# ---------- builder: resolve deps first (cached layer), then install our code
FROM base AS builder
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /src
COPY pyproject.toml uv.lock ./
COPY api/pyproject.toml api/
COPY worker/pyproject.toml worker/
COPY mcp-server/pyproject.toml mcp-server/
COPY eval/pyproject.toml eval/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-workspace --package kaghaz-worker
COPY api/src api/src
COPY worker/src worker/src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable --package kaghaz-worker

# ---------- runtime base: non-root, no build tools
FROM base AS runtime
RUN groupadd --system --gid 10001 kaghaz \
 && useradd --system --uid 10001 --gid kaghaz --home-dir /app --shell /usr/sbin/nologin kaghaz
WORKDIR /app
# Mount points for named volumes: created here so the non-root user owns them.
RUN mkdir -p /models /data/uploads && chown -R kaghaz:kaghaz /models /data
# Without the last one, transformers downloads a second 2 GB copy of the embedder in the background.
ENV PATH="/app/.venv/bin:$PATH" \
    HF_HOME=/models \
    HF_HUB_DISABLE_TELEMETRY=1 \
    DISABLE_SAFETENSORS_CONVERSION=1

# ---------- api
FROM runtime AS api
# --link: the same layer in both images, and independent of what is below it.
COPY --link --from=builder --chown=10001:10001 /app/.venv /app/.venv
COPY --chown=kaghaz:kaghaz api/alembic.ini api/alembic.ini
COPY --chown=kaghaz:kaghaz api/migrations api/migrations
USER kaghaz
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --retries=5 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2).status != 200)"]
CMD ["uvicorn", "kaghaz.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", \
     "--workers", "1", "--proxy-headers", "--no-server-header"]

# ---------- OCR system packages: before our code, so a code change does not reinstall them
FROM runtime AS ocr
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-urd \
 && rm -rf /var/lib/apt/lists/*

# ---------- worker
FROM ocr AS worker
COPY --link --from=builder --chown=10001:10001 /app/.venv /app/.venv
USER kaghaz
CMD ["celery", "-A", "kaghaz_worker.celery_app:celery_app", "worker", \
     "-Q", "ingest,embed", "--concurrency=1", "--pool=solo", "--loglevel=INFO"]
