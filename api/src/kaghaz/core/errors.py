"""Domain exceptions. The API layer maps these to RFC 9457 problem+json responses.

Lower layers raise these; they never raise HTTP exceptions.
"""

from typing import ClassVar


class KaghazError(Exception):
    """Base class for all expected, user-facing errors."""

    status: ClassVar[int] = 500
    code: ClassVar[str] = "internal_error"
    title: ClassVar[str] = "Internal error"

    def __init__(self, detail: str | None = None) -> None:
        """Create the error with an optional safe-to-show detail (no PII, no internals)."""
        super().__init__(detail or self.title)
        self.detail = detail or self.title


class ValidationFailedError(KaghazError):
    """Input passed schema validation but violates a business rule."""

    status, code, title = 422, "validation_failed", "Validation failed"


class UnauthenticatedError(KaghazError):
    """Missing or invalid credentials."""

    status, code, title = 401, "unauthenticated", "Authentication required"


class ForbiddenError(KaghazError):
    """Authenticated but not allowed."""

    status, code, title = 403, "forbidden", "Not allowed"


class NotFoundError(KaghazError):
    """Resource does not exist or is not visible to this tenant (never reveal which)."""

    status, code, title = 404, "not_found", "Not found"


class ConflictError(KaghazError):
    """State conflict, e.g. duplicate upload."""

    status, code, title = 409, "conflict", "Conflict"


class RateLimitedError(KaghazError):
    """Too many requests."""

    status, code, title = 429, "rate_limited", "Too many requests"


class InsufficientEvidenceError(KaghazError):
    """Sources do not support an answer.

    Normally caught by the chat service and turned into a refusal + clarifying question;
    the 422 mapping applies only if it escapes to the HTTP layer.
    """

    status, code, title = 422, "insufficient_evidence", "Insufficient evidence"


class UpstreamUnavailableError(KaghazError):
    """A dependency (LLM, DB, Redis) failed or timed out."""

    status, code, title = 503, "upstream_unavailable", "Service temporarily unavailable"


class UnusableReplyError(UpstreamUnavailableError):
    """The language model works, but its reply stayed invalid after every repair."""
