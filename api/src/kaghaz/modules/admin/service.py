"""Business logic for admin: decide about uploads that the injection scan stopped."""

from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import AuditAction, DocumentKind, DocumentStatus, ScanStatus
from kaghaz.core.errors import ConflictError, NotFoundError
from kaghaz.core.pagination import Page
from kaghaz.core.principal import Principal
from kaghaz.db.base import utcnow
from kaghaz.db.models import Document, DocumentScan
from kaghaz.jobs.queue import JobQueue
from kaghaz.modules.admin import repository
from kaghaz.modules.admin.schemas import FindingRead, HeldDocument
from kaghaz.modules.audit.service import record

log = structlog.get_logger(__name__)
_REJECTED = "rejected_by_admin"


async def list_held(
    session: AsyncSession, *, limit: int, cursor: UUID | None
) -> Page[HeldDocument]:
    """The tenant's uploads that wait for a decision, with the text that was found."""
    rows = await repository.list_held(session, limit=limit + 1, before=cursor)
    items = [_read(scan, document) for scan, document in rows[:limit]]
    next_cursor = items[-1].document_id if len(rows) > limit else None
    return Page[HeldDocument](items=items, next_cursor=next_cursor)


async def release(
    session: AsyncSession, principal: Principal, document_id: UUID, *, queue: JobQueue
) -> HeldDocument:
    """The upload is harmless: let it be read.

    Raises:
        NotFoundError: There is no such upload in this tenant.
        ConflictError: It is not waiting for a decision.
    """
    scan, document = await _decide(session, principal, document_id, ScanStatus.RELEASED)
    document.status, document.error_code = DocumentStatus.READY.value, None
    is_judgment = document.kind == DocumentKind.JUDGMENT
    if not is_judgment:  # the model may have held it halfway, which left a failed reading
        await repository.requeue_notice(session, document_id)
    result = _read(scan, document)
    await session.commit()
    try:
        if is_judgment:
            await queue.enqueue_index(document_id, principal.tenant_id)
        else:
            await queue.enqueue_notice(document_id, principal.tenant_id)
    except Exception:  # reason: broker outage; a notice can be requested again
        log.exception("enqueue_failed", document_id=str(document_id))
    return result


async def reject(session: AsyncSession, principal: Principal, document_id: UUID) -> HeldDocument:
    """The upload was planted: it is never read. The file stays as evidence.

    Raises:
        NotFoundError: There is no such upload in this tenant.
        ConflictError: It is not waiting for a decision.
    """
    scan, document = await _decide(session, principal, document_id, ScanStatus.REJECTED)
    document.status, document.error_code = DocumentStatus.FAILED.value, _REJECTED
    result = _read(scan, document)
    await session.commit()
    return result


async def _decide(
    session: AsyncSession, principal: Principal, document_id: UUID, decision: ScanStatus
) -> tuple[DocumentScan, Document]:
    row = await repository.get_for_review(session, document_id)
    if row is None:  # absent or another tenant's: indistinguishable on purpose
        raise NotFoundError
    scan, document = row
    if scan.status != ScanStatus.HELD.value:
        raise ConflictError("This document is not waiting for a decision.")
    scan.status, scan.reviewed_by, scan.reviewed_at = decision.value, principal.user_id, utcnow()
    released = decision is ScanStatus.RELEASED
    record(
        session,
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        action=AuditAction.DOCUMENT_RELEASED if released else AuditAction.DOCUMENT_REJECTED,
        target=f"document:{document_id}",
    )
    return scan, document


def _read(scan: DocumentScan, document: Document) -> HeldDocument:
    return HeldDocument(
        document_id=document.id,
        title=document.title,
        kind=DocumentKind(document.kind),
        document_status=DocumentStatus(document.status),
        scan_status=ScanStatus(scan.status),
        findings=[FindingRead.model_validate(f) for f in scan.findings],
        held_at=scan.created_at,
        reviewed_at=scan.reviewed_at,
    )
