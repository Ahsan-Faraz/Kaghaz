"""FastAPI application factory and lifespan.

Process-wide resources (DB engine, Redis, later the ML models) are created once in `lifespan`
and released on shutdown. Never create them per request.
"""

import asyncio
import re
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from starlette.middleware.base import RequestResponseEndpoint

from kaghaz.api.v1 import api_router
from kaghaz.core.config import Settings, get_settings
from kaghaz.core.context import request_id_var
from kaghaz.core.errors import KaghazError
from kaghaz.core.logging import configure_logging
from kaghaz.db.session import create_engine, create_sessionmaker
from kaghaz.http.deps import Resources
from kaghaz.http.limits import BodySizeLimitMiddleware
from kaghaz.jobs.queue import CeleryJobQueue
from kaghaz.llm.factory import create_llm
from kaghaz.ml.embedder import SentenceTransformerEmbedder
from kaghaz.ml.reranker import CrossEncoderReranker
from kaghaz.observability.tracing import create_sink
from kaghaz.privacy.pii import mask_identifiers
from kaghaz.rag.pipeline import Models
from kaghaz.storage.files import FileStore

log = structlog.get_logger(__name__)

_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cache-Control": "no-store",
}
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create shared resources on startup and release them on shutdown."""
    settings = get_settings()
    configure_logging(settings.log_level, json=settings.environment != "local")
    engine = create_engine(str(settings.database_url), pool_size=settings.database_pool_size)
    redis = Redis.from_url(str(settings.redis_url), socket_timeout=2, socket_connect_timeout=2)
    trace_sink = create_sink(settings, mask=mask_identifiers)
    app.state.resources = Resources(
        engine=engine,
        sessionmaker=create_sessionmaker(engine),
        redis=redis,
        store=FileStore(settings.storage_dir),
        queue=CeleryJobQueue(str(settings.redis_url)),
        models=_load_models(settings) if settings.chat_enabled else None,
        answering=asyncio.Semaphore(1),
        trace_sink=trace_sink,
    )
    try:
        yield
    finally:
        await redis.aclose()
        await engine.dispose()
        if trace_sink:
            await asyncio.to_thread(trace_sink.close)


def _load_models(settings: Settings) -> Models:
    return Models(
        SentenceTransformerEmbedder(settings.embedding_model),
        CrossEncoderReranker(settings.reranker_model),
        create_llm(settings),
    )


def _problem(status: int, code: str, title: str, detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        media_type="application/problem+json",
        content={
            "type": f"urn:kaghaz:error:{code}",
            "title": title,
            "status": status,
            "detail": detail,
        },
    )


async def _kaghaz_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Render domain errors as RFC 9457 problem+json."""
    if not isinstance(exc, KaghazError):  # pragma: no cover - registered only for KaghazError
        raise exc
    headers = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else None  # noqa: PLR2004
    response = _problem(exc.status, exc.code, exc.title, exc.detail)
    if headers:
        response.headers.update(headers)
    return response


async def _invalid_request_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Say what is wrong with a request without repeating it: it can hold a password."""
    if not isinstance(exc, RequestValidationError):  # pragma: no cover - see registration
        raise exc
    problems = [{key: e[key] for key in ("type", "loc", "msg")} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": problems})


async def _unhandled_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    """Log the real error, return nothing internal to the client."""
    log.error("unhandled_error", error_type=type(exc).__name__, exc_info=exc)
    return _problem(500, "internal_error", "Internal error", "Something went wrong.")


async def _request_context(request: Request, call_next: RequestResponseEndpoint) -> Response:
    """Attach a request id (client-supplied if well-formed) and security headers."""
    incoming = request.headers.get("X-Request-ID", "")
    request_id = incoming if _REQUEST_ID_RE.match(incoming) else str(uuid.uuid4())
    token = request_id_var.set(request_id)
    structlog.contextvars.bind_contextvars(request_id=request_id)
    try:
        response = await call_next(request)
    finally:
        structlog.contextvars.unbind_contextvars("request_id")
        request_id_var.reset(token)
    response.headers.update(_SECURITY_HEADERS)
    response.headers["X-Request-ID"] = request_id
    if get_settings().environment == "production":
        response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    return response


def create_app() -> FastAPI:
    """Build the FastAPI application."""
    settings = get_settings()
    is_prod = settings.environment == "production"
    app = FastAPI(
        title="Kaghaz API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if is_prod else "/docs",
        redoc_url=None,
        openapi_url=None if is_prod else "/openapi.json",
    )
    app.middleware("http")(_request_context)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    # Multipart overhead allowance on top of the file limit.
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=(settings.max_upload_mb + 1) * 1_048_576)
    app.add_exception_handler(KaghazError, _kaghaz_error_handler)
    app.add_exception_handler(RequestValidationError, _invalid_request_handler)
    app.add_exception_handler(Exception, _unhandled_error_handler)
    app.include_router(api_router)
    return app
