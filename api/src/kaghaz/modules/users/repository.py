"""User queries. Tenant scoping comes from RLS on the session."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import Role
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


async def lock_admins(session: AsyncSession) -> set[UUID]:
    """The tenant's active admins, locked until the transaction ends."""
    stmt = (
        select(User)
        .where(User.role == Role.ADMIN.value, User.is_active)
        .order_by(User.id)  # always the same order, so two admins cannot deadlock
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return {user.id for user in await session.scalars(stmt)}
