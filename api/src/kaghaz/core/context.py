"""Request-scoped context held in contextvars (safe across async tasks)."""

from contextvars import ContextVar

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)
