"""API key queries. Tenant scoping comes from RLS on the session."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.db.models import ApiKey


def add(session: AsyncSession, key: ApiKey) -> None:
    """Stage a new key."""
    session.add(key)


async def get(session: AsyncSession, key_id: UUID) -> ApiKey | None:
    """Key by id within the session's tenant."""
    return await session.get(ApiKey, key_id)


async def list_page(session: AsyncSession, *, limit: int, before: UUID | None) -> list[ApiKey]:
    """Newest first (UUIDv7 ids are time-ordered)."""
    stmt = select(ApiKey).order_by(ApiKey.id.desc()).limit(limit)
    if before is not None:
        stmt = stmt.where(ApiKey.id < before)
    return list((await session.scalars(stmt)).all())
