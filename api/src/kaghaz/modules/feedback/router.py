"""Routes for reported answers. Everyone may report; only admins review."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from kaghaz.core.enums import ReportStatus
from kaghaz.core.pagination import MAX_PAGE_SIZE, Page
from kaghaz.core.principal import Principal
from kaghaz.http.deps import RateLimiterDep, ResourcesDep, TenantSession, require
from kaghaz.modules.chat.recent import RecentAnswers
from kaghaz.modules.feedback import service
from kaghaz.modules.feedback.schemas import (
    CauseRead,
    ConfirmCreate,
    Correction,
    ReportCreate,
    ReportCreated,
    ReportDetail,
    ReportRead,
    TestCaseRead,
)
from kaghaz.security.permissions import Permission

router = APIRouter(prefix="/feedback", tags=["feedback"])
Reporter = Annotated[Principal, Depends(require(Permission.FEEDBACK_REPORT))]
Reviewer = Annotated[Principal, Depends(require(Permission.FEEDBACK_REVIEW))]


@router.post(
    "",
    response_model=ReportCreated,
    status_code=status.HTTP_201_CREATED,
    summary="Report a wrong answer",
    responses={
        404: {"description": "Answer too old, or no such task"},
        409: {"description": "Already reported, or the task has no answer yet"},
        429: {"description": "Too many reports"},
    },
)
async def report(
    data: ReportCreate,
    session: TenantSession,
    principal: Reporter,
    resources: ResourcesDep,
    limiter: RateLimiterDep,
) -> ReportCreated:
    """Saves the masked question, the answer, its passages and a task's steps for review."""
    recent = RecentAnswers(resources.redis)
    return await service.report(session, principal, data, recent=recent, limiter=limiter)


@router.get("", response_model=Page[ReportRead], summary="List reported answers")
async def list_reports(
    session: TenantSession,
    _principal: Reviewer,
    status: ReportStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    cursor: UUID | None = None,
) -> Page[ReportRead]:
    """Newest first."""
    return await service.list_reports(session, status=status, limit=limit, cursor=cursor)


@router.get(
    "/{report_id}",
    response_model=ReportDetail,
    summary="One reported answer",
    responses={404: {"description": "Not found"}},
)
async def get_report(report_id: UUID, session: TenantSession, _principal: Reviewer) -> ReportDetail:
    """With the passages the answer was written from."""
    return await service.get_report(session, report_id)


@router.post(
    "/{report_id}/cause",
    response_model=CauseRead,
    summary="Suggest which stage failed",
    responses={404: {"description": "Not found"}},
)
async def find_cause(
    report_id: UUID, data: Correction, session: TenantSession, _principal: Reviewer
) -> CauseRead:
    """Compares the right answer with the stored law and the passages found. Saves nothing."""
    return await service.find_cause(session, report_id, data)


@router.post(
    "/{report_id}/confirm",
    response_model=ReportRead,
    summary="Confirm a mistake",
    responses={404: {"description": "Not found"}, 409: {"description": "Already reviewed"}},
)
async def confirm(
    report_id: UUID, data: ConfirmCreate, session: TenantSession, principal: Reviewer
) -> ReportRead:
    """Records the cause and the right answer, and builds the test case."""
    return await service.confirm(session, principal, report_id, data)


@router.post(
    "/{report_id}/reject",
    response_model=ReportRead,
    summary="Close a report: the answer was right",
    responses={404: {"description": "Not found"}, 409: {"description": "Already reviewed"}},
)
async def reject(report_id: UUID, session: TenantSession, principal: Reviewer) -> ReportRead:
    """No test is made."""
    return await service.reject(session, principal, report_id)


@router.post(
    "/{report_id}/test-case",
    response_model=TestCaseRead,
    summary="Get the test case of a confirmed mistake",
    responses={404: {"description": "Not found"}, 409: {"description": "Not confirmed yet"}},
)
async def promote(report_id: UUID, session: TenantSession, principal: Reviewer) -> TestCaseRead:
    """A person adds it to ``eval/regressions.jsonl`` with ``kaghaz-eval add-regression``."""
    return await service.promote(session, principal, report_id)
