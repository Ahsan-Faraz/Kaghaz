"""Document routes: upload, library, pages, lines, original file."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Path, Query, Response, UploadFile, status
from fastapi.responses import FileResponse

from kaghaz.core.enums import DocumentKind, DocumentStatus
from kaghaz.core.pagination import MAX_PAGE_SIZE, Page
from kaghaz.core.principal import Principal
from kaghaz.http.deps import JobQueueDep, SettingsDep, StoreDep, TenantSession, require
from kaghaz.modules.documents import service
from kaghaz.modules.documents.schemas import DocumentRead, DocumentScope, LineRead, PageRead
from kaghaz.security.permissions import Permission

router = APIRouter(prefix="/documents", tags=["documents"])
Reader = Annotated[Principal, Depends(require(Permission.DOCUMENTS_READ))]
Writer = Annotated[Principal, Depends(require(Permission.DOCUMENTS_WRITE))]


@router.post(
    "",
    response_model=DocumentRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload a notice (PDF)",
    responses={200: {"model": DocumentRead, "description": "Identical file already uploaded"}},
)
async def upload_document(
    *,
    response: Response,
    session: TenantSession,
    principal: Writer,
    settings: SettingsDep,
    store: StoreDep,
    queue: JobQueueDep,
    file: Annotated[UploadFile, File(description="PDF, max size and pages per server limits")],
    title: Annotated[str | None, Form(max_length=200)] = None,
) -> DocumentRead:
    """Validates and stores the PDF, then queues ingestion. Poll the document for progress."""
    result = await service.upload(
        session,
        principal,
        settings=settings,
        store=store,
        queue=queue,
        reader=file,
        title=title,
        filename=file.filename,
    )
    if not result.created:
        response.status_code = status.HTTP_200_OK
    return result.document


@router.get("", response_model=Page[DocumentRead], summary="Document library")
async def list_documents(
    *,
    session: TenantSession,
    _principal: Reader,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    cursor: UUID | None = None,
    scope: DocumentScope = "all",
    kind: DocumentKind | None = None,
    status_filter: Annotated[DocumentStatus | None, Query(alias="status")] = None,
) -> Page[DocumentRead]:
    """Own documents plus the shared law corpus, newest first."""
    return await service.list_documents(
        session, limit=limit, cursor=cursor, scope=scope, kind=kind, status=status_filter
    )


@router.get("/{document_id}", response_model=DocumentRead, summary="Get a document")
async def get_document(
    document_id: UUID, session: TenantSession, _principal: Reader
) -> DocumentRead:
    """Metadata and ingestion progress."""
    return await service.get_document(session, document_id)


@router.get("/{document_id}/pages", response_model=list[PageRead], summary="Pages of a document")
async def list_pages(
    document_id: UUID, session: TenantSession, _principal: Reader
) -> list[PageRead]:
    """Page sizes, OCR flag and layout regions."""
    return await service.list_pages(session, document_id)


@router.get(
    "/{document_id}/pages/{page_no}/lines",
    response_model=list[LineRead],
    summary="Text lines with bounding boxes",
)
async def list_lines(
    document_id: UUID,
    page_no: Annotated[int, Path(ge=1)],
    session: TenantSession,
    _principal: Reader,
) -> list[LineRead]:
    """Used by the PDF viewer to highlight passages."""
    return await service.list_lines(session, document_id, page_no)


@router.get(
    "/{document_id}/file",
    response_class=FileResponse,
    summary="Original PDF",
    responses={200: {"content": {"application/pdf": {}}}},
)
async def get_file(
    document_id: UUID, session: TenantSession, store: StoreDep, _principal: Reader
) -> FileResponse:
    """Streams the stored PDF (inline, generic filename: no user-supplied names in headers)."""
    path = await service.file_path(session, store, document_id)
    return FileResponse(
        path,
        media_type="application/pdf",
        filename="document.pdf",
        content_disposition_type="inline",
    )
