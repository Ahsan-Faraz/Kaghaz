"""Audit log queries. Insert and read only (the table is append-only)."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.db.models import AuditLog, User


def add_entry(session: AsyncSession, entry: AuditLog) -> None:
    """Stage an audit entry in the current transaction."""
    session.add(entry)


async def list_entries(
    session: AsyncSession, *, limit: int, before: UUID | None
) -> list[tuple[AuditLog, str | None]]:
    """Entries with the user's email, newest first. RLS limits rows to the session's tenant."""
    stmt = (
        select(AuditLog, User.email)
        .outerjoin(User, User.id == AuditLog.user_id)
        .order_by(AuditLog.id.desc())
        .limit(limit)
    )
    if before is not None:
        stmt = stmt.where(AuditLog.id < before)
    return [(entry, email) for entry, email in await session.execute(stmt)]
