"""Judgment routes: search, one case, upload of a firm's own file, corrections."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status

from kaghaz.core.enums import CaseTopic, Court
from kaghaz.core.pagination import Page
from kaghaz.core.principal import Principal
from kaghaz.http.deps import (
    EmbedderDep,
    JobQueueDep,
    RateLimiterDep,
    SettingsDep,
    StoreDep,
    TenantSession,
    require,
)
from kaghaz.modules.documents.schemas import DocumentRead
from kaghaz.modules.judgments import service
from kaghaz.modules.judgments.schemas import CaseFactsUpdate, CaseRead, CaseScope
from kaghaz.rag.judgments import CaseFilter
from kaghaz.security.permissions import Permission

router = APIRouter(prefix="/judgments", tags=["judgments"])
Reader = Annotated[Principal, Depends(require(Permission.DOCUMENTS_READ))]
Writer = Annotated[Principal, Depends(require(Permission.DOCUMENTS_WRITE))]


@router.get(
    "",
    response_model=Page[CaseRead],
    summary="Search judgments",
    responses={429: {"description": "Too many searches"}, 503: {"description": "No search model"}},
)
async def find_judgments(
    *,
    session: TenantSession,
    principal: Reader,
    embedder: EmbedderDep,
    limiter: RateLimiterDep,
    q: Annotated[str | None, Query(max_length=300, description="What the case is about")] = None,
    court: Court | None = None,
    topic: CaseTopic | None = None,
    section: Annotated[str | None, Query(max_length=20, examples=["122(9)", "7E"])] = None,
    scope: CaseScope = "all",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    cursor: UUID | None = None,
) -> Page[CaseRead]:
    """Published judgments and the caller's own case files. Passages are the court's own words."""
    chosen = CaseFilter(
        court=court,
        topic=topic,
        section=service.base_section(section),
        own_only=scope == "own",
        published_only=scope == "published",
    )
    return await service.find(
        session,
        principal,
        question=q.strip() if q else None,
        chosen=chosen,
        limit=limit,
        cursor=cursor,
        embedder=embedder,
        limiter=limiter,
    )


@router.get("/{document_id}", response_model=CaseRead, summary="Get a judgment")
async def get_judgment(document_id: UUID, session: TenantSession, _principal: Reader) -> CaseRead:
    """Facts of one judgment. A new upload appears once its pages have been read."""
    return await service.get(session, document_id)


@router.post(
    "",
    response_model=DocumentRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload a case file of your own (PDF)",
    responses={
        200: {"model": DocumentRead, "description": "Identical file already uploaded"},
        409: {"description": "The file was uploaded before as a notice"},
    },
)
async def upload_judgment(
    *,
    response: Response,
    session: TenantSession,
    principal: Writer,
    settings: SettingsDep,
    store: StoreDep,
    queue: JobQueueDep,
    limiter: RateLimiterDep,
    file: Annotated[UploadFile, File(description="PDF, max size and pages per server limits")],
    title: Annotated[str | None, Form(max_length=200)] = None,
) -> DocumentRead:
    """Only the caller's own organisation can find or open it. Poll the document for progress."""
    result = await service.upload(
        session,
        principal,
        settings=settings,
        store=store,
        queue=queue,
        limiter=limiter,
        reader=file,
        title=title,
        filename=file.filename,
    )
    if not result.created:
        response.status_code = status.HTTP_200_OK
    return result.document


@router.patch("/{document_id}", response_model=CaseRead, summary="Correct the facts of a case file")
async def correct_judgment(
    document_id: UUID, body: CaseFactsUpdate, session: TenantSession, principal: Writer
) -> CaseRead:
    """For the caller's own case files; published judgments cannot be changed."""
    return await service.correct_facts(session, principal, document_id, body)
