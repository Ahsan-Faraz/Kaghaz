"""Redis fixed-window rate limiting.

Keys must never contain raw PII: callers pass hashed identifiers (see :func:`key_part`).
"""

import hashlib
from dataclasses import dataclass

from redis.asyncio import Redis

from kaghaz.core.errors import RateLimitedError


@dataclass(frozen=True, slots=True)
class Limit:
    """``max_hits`` allowed per ``window_seconds``."""

    max_hits: int
    window_seconds: int


LOGIN_PER_IP = Limit(max_hits=30, window_seconds=900)
LOGIN_PER_ACCOUNT = Limit(max_hits=10, window_seconds=900)
REGISTER_PER_IP = Limit(max_hits=5, window_seconds=3600)
REFRESH_PER_IP = Limit(max_hits=60, window_seconds=900)
CHAT_PER_USER = Limit(max_hits=20, window_seconds=600)
AGENT_PER_USER = Limit(max_hits=10, window_seconds=600)
NOTICES_PER_USER = Limit(max_hits=20, window_seconds=3600)
REPORTS_PER_USER = Limit(max_hits=30, window_seconds=3600)
CASE_SEARCHES_PER_USER = Limit(max_hits=120, window_seconds=600)
CASE_UPLOADS_PER_USER = Limit(max_hits=60, window_seconds=3600)
LOOKUPS_PER_KEY = Limit(max_hits=60, window_seconds=600)
WRONG_KEYS_PER_IP = Limit(max_hits=30, window_seconds=900)


def key_part(value: str) -> str:
    """Stable, non-reversible key fragment for identifiers such as emails."""
    return hashlib.sha256(value.lower().encode()).hexdigest()[:32]


class RateLimiter:
    """Counts hits per key and window; raises when the limit is exceeded."""

    def __init__(self, redis: Redis, *, prefix: str = "rl") -> None:
        """Wrap a shared async Redis client."""
        self._redis = redis
        self._prefix = prefix

    async def hit(self, bucket: str, identifier: str, limit: Limit) -> None:
        """Record one hit.

        Raises:
            RateLimitedError: if this hit exceeds the limit.
        """
        key = f"{self._prefix}:{bucket}:{identifier}"
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.incr(key)
            pipe.expire(key, limit.window_seconds, nx=True)
            count, _ = await pipe.execute()
        if int(count) > limit.max_hits:
            raise RateLimitedError
