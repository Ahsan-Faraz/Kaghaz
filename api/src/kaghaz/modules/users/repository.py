"""User queries. Tenant scoping comes from RLS on the session."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.db.models import User


async def get(session: AsyncSession, user_id: UUID) -> User | None:
    """User by id within the session's tenant."""
    return await session.get(User, user_id)


async def list_page(session: AsyncSession, *, limit: int, before: UUID | None) -> list[User]:
    """Newest first (UUIDv7 ids are time-ordered)."""
    stmt = select(User).order_by(User.id.desc()).limit(limit)
    if before is not None:
        stmt = stmt.where(User.id < before)
    return list((await session.scalars(stmt)).all())


def add(session: AsyncSession, user: User) -> None:
    """Stage a new user."""
    session.add(user)
