"""HTTP routes for notices. Thin: validate, call service, return schema."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from kaghaz.core.pagination import MAX_PAGE_SIZE, Page
from kaghaz.core.principal import Principal
from kaghaz.http.deps import JobQueueDep, RateLimiterDep, SettingsDep, TenantSession, require
from kaghaz.modules.notices import service
from kaghaz.modules.notices.schemas import DraftReply, NoticeCreate, NoticeRead, NoticeSummary
from kaghaz.security.permissions import Permission

router = APIRouter(prefix="/notices", tags=["notices"])
Reader = Annotated[Principal, Depends(require(Permission.NOTICES_READ))]
Writer = Annotated[Principal, Depends(require(Permission.NOTICES_WRITE))]


@router.post(
    "",
    response_model=NoticeSummary,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Read an uploaded notice again",
    responses={
        404: {"description": "No such upload"},
        409: {"description": "Not ready, or being read"},
        429: {"description": "Too many requests"},
    },
)
async def request_reading(
    data: NoticeCreate,
    session: TenantSession,
    principal: Writer,
    queue: JobQueueDep,
    limiter: RateLimiterDep,
) -> NoticeSummary:
    """Uploads are read once automatically, in English. Use this for another language or a retry."""
    return await service.request_reading(session, principal, data, queue=queue, limiter=limiter)


@router.get("", response_model=Page[NoticeSummary], summary="List notices")
async def list_notices(
    session: TenantSession,
    _principal: Reader,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    cursor: UUID | None = None,
) -> Page[NoticeSummary]:
    """Newest first."""
    return await service.list_notices(session, limit=limit, cursor=cursor)


@router.get(
    "/{notice_id}",
    response_model=NoticeRead,
    summary="One notice: fields, explanation, days left",
    responses={404: {"description": "Not found"}},
)
async def get_notice(
    notice_id: UUID, session: TenantSession, settings: SettingsDep, _principal: Reader
) -> NoticeRead:
    """Personal details are shown to the tenant that uploaded the notice only."""
    return await service.get_notice(session, settings, notice_id)


@router.post(
    "/{notice_id}/draft-reply",
    response_model=DraftReply,
    summary="Draft a reply to review before sending",
    responses={404: {"description": "Not found"}, 409: {"description": "Not read yet"}},
)
async def create_draft(
    notice_id: UUID, session: TenantSession, settings: SettingsDep, principal: Writer
) -> DraftReply:
    """Returns text with blanks to fill in. Nothing is stored or sent."""
    return await service.create_draft(session, principal, settings, notice_id)
