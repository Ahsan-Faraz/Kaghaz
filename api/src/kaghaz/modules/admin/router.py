"""HTTP routes for admin. Thin: validate, call service, return schema."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from kaghaz.core.pagination import MAX_PAGE_SIZE, Page
from kaghaz.core.principal import Principal
from kaghaz.http.deps import JobQueueDep, TenantSession, require
from kaghaz.modules.admin import service
from kaghaz.modules.admin.schemas import HeldDocument
from kaghaz.security.permissions import Permission

router = APIRouter(prefix="/admin/held-documents", tags=["admin"])
Reviewer = Annotated[Principal, Depends(require(Permission.DOCUMENTS_REVIEW))]


@router.get("", response_model=Page[HeldDocument], summary="Uploads held for review")
async def list_held(
    session: TenantSession,
    _principal: Reviewer,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    cursor: UUID | None = None,
) -> Page[HeldDocument]:
    """Newest first, with the suspicious text of each."""
    return await service.list_held(session, limit=limit, cursor=cursor)


@router.post(
    "/{document_id}/release",
    response_model=HeldDocument,
    summary="Release a held upload",
    responses={404: {"description": "Not found"}, 409: {"description": "Not held"}},
)
async def release(
    document_id: UUID, session: TenantSession, principal: Reviewer, queue: JobQueueDep
) -> HeldDocument:
    """It was harmless. It is now read as a notice."""
    return await service.release(session, principal, document_id, queue=queue)


@router.post(
    "/{document_id}/reject",
    response_model=HeldDocument,
    summary="Reject a held upload",
    responses={404: {"description": "Not found"}, 409: {"description": "Not held"}},
)
async def reject(document_id: UUID, session: TenantSession, principal: Reviewer) -> HeldDocument:
    """It is never read. The file is kept."""
    return await service.reject(session, principal, document_id)
