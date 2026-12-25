"""Document queries. Visibility (own tenant + public corpus) is enforced by RLS."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import DocumentKind
from kaghaz.db.models import Document, Page, PageLine


async def get(session: AsyncSession, document_id: UUID) -> Document | None:
    """A visible document by id."""
    return await session.get(Document, document_id)


async def find_by_hash(session: AsyncSession, tenant_id: UUID, sha256: bytes) -> Document | None:
    """The tenant's existing upload with identical bytes, if any."""
    stmt = select(Document).where(Document.tenant_id == tenant_id, Document.sha256 == sha256)
    return (await session.scalars(stmt)).first()


def add(session: AsyncSession, document: Document) -> None:
    """Stage a new document."""
    session.add(document)


async def list_page(
    session: AsyncSession,
    *,
    limit: int,
    before: UUID | None,
    scope: str,
    kind: str | None,
    status: str | None,
) -> list[Document]:
    """Newest first, filtered. Judgments have their own library, so they must be asked for."""
    stmt = select(Document).order_by(Document.id.desc()).limit(limit)
    if before is not None:
        stmt = stmt.where(Document.id < before)
    if scope == "public":
        stmt = stmt.where(Document.tenant_id.is_(None))
    elif scope == "tenant":
        stmt = stmt.where(Document.tenant_id.is_not(None))
    if kind is None:
        stmt = stmt.where(Document.kind != DocumentKind.JUDGMENT.value)
    else:
        stmt = stmt.where(Document.kind == kind)
    if status is not None:
        stmt = stmt.where(Document.status == status)
    return list((await session.scalars(stmt)).all())


async def pages(session: AsyncSession, document_id: UUID) -> list[Page]:
    """All pages of a document in order."""
    stmt = select(Page).where(Page.document_id == document_id).order_by(Page.page_no)
    return list((await session.scalars(stmt)).all())


async def lines(session: AsyncSession, document_id: UUID, page_no: int) -> list[PageLine]:
    """Lines of one page in reading order."""
    stmt = (
        select(PageLine)
        .where(PageLine.document_id == document_id, PageLine.page_no == page_no)
        .order_by(PageLine.line_no)
    )
    return list((await session.scalars(stmt)).all())
