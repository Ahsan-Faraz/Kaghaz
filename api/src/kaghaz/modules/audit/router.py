"""Audit log routes (admins only)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from kaghaz.core.pagination import MAX_PAGE_SIZE, Page
from kaghaz.http.deps import TenantSession, require
from kaghaz.modules.audit import service
from kaghaz.modules.audit.schemas import AuditEntryRead
from kaghaz.security.permissions import Permission

router = APIRouter(
    prefix="/audit", tags=["audit"], dependencies=[Depends(require(Permission.AUDIT_READ))]
)


@router.get("", response_model=Page[AuditEntryRead], summary="List audit log entries")
async def list_audit(
    session: TenantSession,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    cursor: UUID | None = None,
) -> Page[AuditEntryRead]:
    """Newest first, cursor-paginated."""
    return await service.list_entries(session, limit=limit, cursor=cursor)
