"""Scan an upload before any model reads it, and hold it for an admin if something is wrong."""

import asyncio
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from uuid import UUID

import pymupdf
import structlog
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import AuditAction, DocumentStatus, ScanStatus
from kaghaz.db.models import AuditLog, Document, DocumentScan, PageLine
from kaghaz.ingest.hidden import hidden_lines
from kaghaz.privacy.pii import mask_identifiers
from kaghaz.security.injection import Finding, ScanLine, scan
from kaghaz.storage.files import FileStore

log = structlog.get_logger(__name__)
HELD = "held_for_review"
_MAX_FINDINGS = 20


async def get_scan(session: AsyncSession, document_id: UUID) -> DocumentScan | None:
    """The scan of a document, read again from the database."""
    stmt = (
        select(DocumentScan)
        .where(DocumentScan.document_id == document_id)
        .execution_options(populate_existing=True)
    )
    return (await session.scalars(stmt)).first()


async def scan_upload(session: AsyncSession, store: FileStore, document: Document) -> bool:
    """Scan a tenant's upload once. The caller commits.

    Args:
        session: Session of the tenant that owns the document.
        store: Where the PDF is.
        document: An upload whose pages are all read.

    Returns:
        Whether the document may be read. An admin's earlier decision stands.
    """
    if existing := await get_scan(session, document.id):
        return existing.status in {ScanStatus.CLEAN, ScanStatus.RELEASED}
    stmt = (
        select(PageLine.page_no, PageLine.text)
        .where(PageLine.document_id == document.id)
        .order_by(PageLine.page_no, PageLine.line_no)
    )
    printed = [ScanLine(row.page_no, row.text) for row in await session.execute(stmt)]
    hidden = await asyncio.to_thread(_hidden, store.path(document.storage_key))
    if findings := scan([*printed, *hidden]):
        await hold(session, document, findings)
        return False
    await _save(session, document, ScanStatus.CLEAN, [])
    return True


async def ensure_scanned(session: AsyncSession, store: FileStore, document_id: UUID) -> None:
    """Scan a ready upload that has no scan yet."""
    document = await session.get(Document, document_id)
    if document and document.tenant_id and document.status == DocumentStatus.READY:
        await scan_upload(session, store, document)
        await session.commit()


async def hold(session: AsyncSession, document: Document, findings: Sequence[Finding]) -> None:
    """Stop a document until an admin has looked at it. The caller commits."""
    if document.tenant_id is None:
        raise ValueError("published law is never held")
    await _save(session, document, ScanStatus.HELD, findings)
    document.status, document.error_code = DocumentStatus.QUARANTINED.value, HELD
    session.add(
        AuditLog(
            tenant_id=document.tenant_id,
            action=AuditAction.DOCUMENT_HELD.value,
            target=f"document:{document.id}",
        )
    )
    rules = sorted({f.rule for f in findings})
    log.warning("document_held", document_id=str(document.id), rules=rules)


async def _save(
    session: AsyncSession, document: Document, status: ScanStatus, findings: Sequence[Finding]
) -> None:
    kept = [asdict(f) | {"excerpt": mask_identifiers(f.excerpt)} for f in findings[:_MAX_FINDINGS]]
    values = {"status": status.value, "findings": kept}
    await session.execute(
        insert(DocumentScan)
        .values(tenant_id=document.tenant_id, document_id=document.id, **values)
        .on_conflict_do_update(index_elements=[DocumentScan.document_id], set_=values)
    )


def _hidden(path: Path) -> list[ScanLine]:
    with pymupdf.open(path, filetype="pdf") as pdf:
        return [line for n, page in enumerate(pdf, start=1) for line in hidden_lines(page, n)]
