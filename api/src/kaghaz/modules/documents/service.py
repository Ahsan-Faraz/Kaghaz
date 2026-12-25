"""Document use-cases: upload (validate, store, queue), library listing, pages, lines, file."""

from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import structlog
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.config import Settings
from kaghaz.core.enums import AuditAction, DocumentKind, DocumentStatus
from kaghaz.core.errors import ConflictError, NotFoundError
from kaghaz.core.pagination import Page
from kaghaz.core.principal import Principal
from kaghaz.db.models import Document
from kaghaz.ingest.intake import AsyncReader, stage_stream
from kaghaz.jobs.queue import JobQueue
from kaghaz.modules.audit.service import record
from kaghaz.modules.documents import repository
from kaghaz.modules.documents.schemas import DocumentRead, DocumentScope, LineRead, PageRead
from kaghaz.security.uploads import safe_title
from kaghaz.storage.files import FileStore

log = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class UploadResult:
    """The document and whether this call created it (False = identical file already there)."""

    document: DocumentRead
    created: bool


async def upload(
    session: AsyncSession,
    principal: Principal,
    *,
    settings: Settings,
    store: FileStore,
    queue: JobQueue,
    reader: AsyncReader,
    title: str | None,
    filename: str | None,
    kind: DocumentKind = DocumentKind.NOTICE,
) -> UploadResult:
    """Validate and store a tenant upload, then queue ingestion. Duplicates are returned as-is.

    Raises:
        ConflictError: The same file was uploaded before as another kind of document.
    """
    staged = await stage_stream(
        store,
        reader,
        tenant_id=principal.tenant_id,
        max_bytes=settings.max_upload_mb * 1_048_576,
        max_pages=settings.max_upload_pages,
    )
    sha = bytes.fromhex(staged.info.sha256_hex)
    existing = await repository.find_by_hash(session, principal.tenant_id, sha)
    if existing is not None:
        return _already_there(existing, kind)

    document = Document(
        tenant_id=principal.tenant_id,
        uploaded_by=principal.user_id,
        kind=kind.value,
        title=safe_title(title or filename),
        storage_key=staged.storage_key,
        sha256=sha,
        size_bytes=staged.info.size_bytes,
        status=DocumentStatus.QUEUED.value,
        page_count=staged.info.page_count,
    )
    repository.add(session, document)
    try:
        await session.flush()
    except IntegrityError:  # concurrent identical upload won the race
        await session.rollback()
        existing = await repository.find_by_hash(session, principal.tenant_id, sha)
        if existing is None:
            raise
        return _already_there(existing, kind)
    record(
        session,
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        action=AuditAction.DOCUMENT_UPLOADED,
        target=f"document:{document.id}",
    )
    await session.commit()
    await session.refresh(document)

    # After commit, so the worker can see the row. If this fails the document stays `queued`
    # and is picked up by requeue tooling; the upload itself succeeded.
    try:
        await queue.enqueue_ingest(document.id, principal.tenant_id)
    except Exception:  # reason: broker outage must not fail a stored upload
        log.exception("enqueue_failed", document_id=str(document.id))
    return UploadResult(DocumentRead.model_validate(document), created=True)


def _already_there(existing: Document, kind: DocumentKind) -> UploadResult:
    if existing.kind != kind.value:
        raise ConflictError(f"This file was already uploaded as a {existing.kind}.")
    return UploadResult(DocumentRead.model_validate(existing), created=False)


async def list_documents(
    session: AsyncSession,
    *,
    limit: int,
    cursor: UUID | None,
    scope: DocumentScope,
    kind: DocumentKind | None,
    status: DocumentStatus | None,
) -> Page[DocumentRead]:
    """The library: own documents plus the public corpus (RLS decides visibility)."""
    rows = await repository.list_page(
        session,
        limit=limit + 1,
        before=cursor,
        scope=scope,
        kind=kind.value if kind else None,
        status=status.value if status else None,
    )
    items = [DocumentRead.model_validate(d) for d in rows[:limit]]
    return Page[DocumentRead](items=items, next_cursor=items[-1].id if len(rows) > limit else None)


async def get_document(session: AsyncSession, document_id: UUID) -> DocumentRead:
    """One visible document."""
    return DocumentRead.model_validate(await _visible(session, document_id))


async def list_pages(session: AsyncSession, document_id: UUID) -> list[PageRead]:
    """Pages of a visible document."""
    await _visible(session, document_id)
    return [PageRead.model_validate(p) for p in await repository.pages(session, document_id)]


async def list_lines(session: AsyncSession, document_id: UUID, page_no: int) -> list[LineRead]:
    """Text lines (with bboxes) of one page of a visible document."""
    document = await _visible(session, document_id)
    if not 1 <= page_no <= document.page_count:
        raise NotFoundError
    return [
        LineRead.model_validate(r) for r in await repository.lines(session, document_id, page_no)
    ]


async def file_path(session: AsyncSession, store: FileStore, document_id: UUID) -> Path:
    """Path of the stored PDF for a visible document."""
    document = await _visible(session, document_id)
    path = store.path(document.storage_key)
    if not path.is_file():
        raise NotFoundError
    return path


async def _visible(session: AsyncSession, document_id: UUID) -> Document:
    document = await repository.get(session, document_id)
    if document is None:  # absent or another tenant's: indistinguishable on purpose
        raise NotFoundError
    return document
