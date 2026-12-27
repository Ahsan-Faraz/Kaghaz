"""Tenant API keys for other programs, such as the MCP server.

A key can only look things up. It is not a user: the endpoints that take a key take nothing else,
and every other endpoint refuses it.
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from sqlalchemy import or_, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.types import TenantId
from kaghaz.db.base import utcnow
from kaghaz.db.models import ApiKey

PREFIX = "kaghaz_"  # lets people and secret scanners recognise a leaked key
_LOOKUP = text("SELECT id, tenant_id, reads_notices FROM kaghaz_auth_api_key(:key_hash)")
_USE_NOTED_EVERY = timedelta(minutes=1)


@dataclass(frozen=True, slots=True)
class KeyHolder:
    """The program behind a valid key, and the tenant it looks things up for."""

    key_id: UUID
    tenant_id: TenantId
    reads_notices: bool


def new_api_key() -> tuple[str, bytes]:
    """Return ``(key, sha256_digest)``. Only the digest is stored."""
    key = PREFIX + secrets.token_urlsafe(32)
    return key, hash_api_key(key)


def hash_api_key(key: str) -> bytes:
    """SHA-256 is enough: a key is 256 random bits, so it cannot be guessed from its hash."""
    return hashlib.sha256(key.encode()).digest()


async def find_holder(session: AsyncSession, key: str) -> KeyHolder | None:
    """Who a key belongs to, or ``None`` if it is unknown, expired or revoked."""
    if not key.startswith(PREFIX):
        return None
    row = (await session.execute(_LOOKUP, {"key_hash": hash_api_key(key)})).first()
    return KeyHolder(row.id, TenantId(row.tenant_id), row.reads_notices) if row else None


async def note_use(session: AsyncSession, holder: KeyHolder) -> None:
    """Remember when a key was last used, to the minute, so an admin can spot unused keys."""
    now = utcnow()
    await session.execute(
        update(ApiKey)
        .where(
            ApiKey.id == holder.key_id,
            or_(ApiKey.last_used_at.is_(None), ApiKey.last_used_at < now - _USE_NOTED_EVERY),
        )
        .values(last_used_at=now)
    )
