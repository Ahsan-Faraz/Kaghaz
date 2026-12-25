"""Database queries for admin. RLS limits every row to the tenant."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import ScanStatus
from kaghaz.db.models import Document, DocumentScan


async def list_held(
    session: AsyncSession, *, limit: int, before: UUID | None
) -> list[tuple[DocumentScan, Document]]:
    """Uploads waiting for a decision, newest first."""
    stmt = (
        select(DocumentScan, Document)
        .join(Document, Document.id == DocumentScan.document_id)
        .where(DocumentScan.status == ScanStatus.HELD.value)
        .order_by(DocumentScan.document_id.desc())
        .limit(limit)
    )
    if before is not None:
        stmt = stmt.where(DocumentScan.document_id < before)
    return [(scan, document) for scan, document in (await session.execute(stmt)).all()]


async def get_for_review(
    session: AsyncSession, document_id: UUID
) -> tuple[DocumentScan, Document] | None:
    """The scan and its document, locked until the transaction ends."""
    stmt = (
        select(DocumentScan, Document)
        .join(Document, Document.id == DocumentScan.document_id)
        .where(DocumentScan.document_id == document_id)
        .with_for_update()
    )
    row = (await session.execute(stmt)).first()
    return (row[0], row[1]) if row else None
