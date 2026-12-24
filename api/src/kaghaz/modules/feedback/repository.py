"""Report queries. Tenant scoping comes from RLS on the session."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import ReportStatus
from kaghaz.core.types import TaxYear
from kaghaz.db.models import AnswerFeedback, Chunk, Document
from kaghaz.rag.retrieve import within
from kaghaz.rag.schemas import SearchScope

_MAX_MATCHES = 200


def add(session: AsyncSession, report: AnswerFeedback) -> None:
    """Stage a new report."""
    session.add(report)


async def get(
    session: AsyncSession, report_id: UUID, *, for_update: bool = False
) -> AnswerFeedback | None:
    """Report by id within the session's tenant."""
    return await session.get(AnswerFeedback, report_id, with_for_update=for_update or None)


async def list_page(
    session: AsyncSession, *, status: ReportStatus | None, limit: int, before: UUID | None
) -> list[AnswerFeedback]:
    """Newest first (UUIDv7 ids are time-ordered)."""
    stmt = select(AnswerFeedback).order_by(AnswerFeedback.id.desc()).limit(limit)
    if status is not None:
        stmt = stmt.where(AnswerFeedback.status == status.value)
    if before is not None:
        stmt = stmt.where(AnswerFeedback.id < before)
    return list((await session.scalars(stmt)).all())


async def law_with_words(
    session: AsyncSession, words: str, year: TaxYear
) -> list[tuple[Chunk, str]]:
    """Published passages in force for a year that hold the words in this order, with titles."""
    phrase = func.phraseto_tsquery("english", words)
    stmt = (
        select(Chunk, Document.title)
        .join(Document, Document.id == Chunk.document_id)
        .where(Chunk.tsv.op("@@")(phrase), *within(SearchScope(tax_year=year, public_only=True)))
        .order_by(Chunk.document_id, Chunk.chunk_no)
        .limit(_MAX_MATCHES)
    )
    return [(chunk, title) for chunk, title in (await session.execute(stmt)).all()]
