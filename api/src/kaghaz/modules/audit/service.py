"""Audit trail. Other services call :func:`record` inside their own transaction."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import AuditAction
from kaghaz.core.pagination import Page
from kaghaz.db.models import AuditLog
from kaghaz.modules.audit import repository
from kaghaz.modules.audit.schemas import AuditEntryRead


def record(
    session: AsyncSession,
    *,
    tenant_id: UUID,
    user_id: UUID | None,
    action: AuditAction,
    target: str | None = None,
) -> None:
    """Stage an audit entry in the caller's transaction. ``target`` must hold no PII."""
    repository.add_entry(
        session, AuditLog(tenant_id=tenant_id, user_id=user_id, action=action.value, target=target)
    )


async def list_entries(
    session: AsyncSession, *, limit: int, cursor: UUID | None
) -> Page[AuditEntryRead]:
    """A page of the tenant's audit log, newest first."""
    rows = await repository.list_entries(session, limit=limit + 1, before=cursor)
    items = [
        AuditEntryRead(
            id=entry.id,
            user_id=entry.user_id,
            user_email=email,
            action=AuditAction(entry.action),
            target=entry.target,
            created_at=entry.created_at,
        )
        for entry, email in rows[:limit]
    ]
    next_cursor = items[-1].id if len(rows) > limit else None
    return Page[AuditEntryRead](items=items, next_cursor=next_cursor)
