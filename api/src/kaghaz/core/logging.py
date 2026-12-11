"""Structured JSON logging with a last-line-of-defence redaction processor.

Primary PII protection is masking before data reaches any logger (privacy/pii.py).
This processor only catches mistakes.
"""

import logging
import re
from collections.abc import MutableMapping
from typing import Any

import structlog

_SECRET_KEYS = re.compile(r"(pass(word)?|secret|token|api[_-]?key|authorization|cookie)", re.I)
_PII_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b\d{5}-\d{7}-\d\b"), "[CNIC]"),
    (re.compile(r"\bPK\d{2}[A-Z]{4}\d{16}\b"), "[IBAN]"),
    (re.compile(r"(?:\+92|0)3\d{2}[- ]?\d{7}\b"), "[PHONE]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[EMAIL]"),
)


def _redact_value(value: Any) -> Any:  # noqa: ANN401  # reason: log values are arbitrary
    if isinstance(value, str):
        for pattern, placeholder in _PII_PATTERNS:
            value = pattern.sub(placeholder, value)
    return value


def redact(
    _logger: Any,  # noqa: ANN401  # reason: structlog processor signature
    _method: str,
    event_dict: MutableMapping[str, Any],
) -> MutableMapping[str, Any]:
    """Structlog processor: drop secret-looking keys and mask PII patterns in values."""
    for key in list(event_dict):
        if _SECRET_KEYS.search(key):
            event_dict[key] = "[REDACTED]"
        else:
            event_dict[key] = _redact_value(event_dict[key])
    return event_dict


def configure_logging(level: str = "INFO", *, json: bool = True) -> None:
    """Configure structlog and stdlib logging once at process start."""
    renderer: structlog.typing.Processor = (
        structlog.processors.JSONRenderer() if json else structlog.dev.ConsoleRenderer()
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.format_exc_info,
            redact,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelNamesMapping()[level]),
        cache_logger_on_first_use=True,
    )
