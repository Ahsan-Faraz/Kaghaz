"""Database queries for notices and their encrypted personal details. RLS limits every row."""

from collections.abc import Mapping
from uuid import UUID

from sqlalchemy import delete, insert, select
from sqlalchemy.dialects.postgresql import insert as upsert
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.db.models import Document, Notice, PageLine, PiiMap


async def get(session: AsyncSession, notice_id: UUID) -> Notice | None:
    """A visible notice by id."""
    return await session.get(Notice, notice_id)


async def get_document(session: AsyncSession, document_id: UUID) -> Document | None:
    """A document the tenant uploaded. Published law is never a notice."""
    stmt = select(Document).where(Document.id == document_id, Document.tenant_id.is_not(None))
    return (await session.scalars(stmt)).first()


async def get_or_create(session: AsyncSession, *, tenant_id: UUID, document_id: UUID) -> Notice:
    """The notice row of a document, locked until the transaction ends."""
    await session.execute(
        upsert(Notice)
        .values(tenant_id=tenant_id, document_id=document_id)
        .on_conflict_do_nothing(index_elements=[Notice.document_id])
    )
    stmt = (
        select(Notice)
        .where(Notice.document_id == document_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return (await session.scalars(stmt)).one()


async def list_page(session: AsyncSession, *, limit: int, before: UUID | None) -> list[Notice]:
    """Newest first (UUIDv7 ids are time-ordered)."""
    stmt = select(Notice).order_by(Notice.id.desc()).limit(limit)
    if before is not None:
        stmt = stmt.where(Notice.id < before)
    return list((await session.scalars(stmt)).all())


async def printed_lines(session: AsyncSession, document_id: UUID) -> list[PageLine]:
    """All lines of a document in reading order."""
    stmt = (
        select(PageLine)
        .where(PageLine.document_id == document_id)
        .order_by(PageLine.page_no, PageLine.line_no)
    )
    return list((await session.scalars(stmt)).all())


async def replace_pii(
    session: AsyncSession, *, tenant_id: UUID, document_id: UUID, encrypted: Mapping[str, bytes]
) -> None:
    """Store the placeholders of a document, instead of any earlier ones."""
    await session.execute(delete(PiiMap).where(PiiMap.document_id == document_id))
    if encrypted:
        owner = {"tenant_id": tenant_id, "document_id": document_id}
        rows = [owner | {"placeholder": p, "value_encrypted": v} for p, v in encrypted.items()]
        await session.execute(insert(PiiMap), rows)


async def get_pii(session: AsyncSession, document_id: UUID) -> dict[str, bytes]:
    """Encrypted values by placeholder."""
    stmt = select(PiiMap.placeholder, PiiMap.value_encrypted).where(
        PiiMap.document_id == document_id
    )
    return {row.placeholder: row.value_encrypted for row in await session.execute(stmt)}
