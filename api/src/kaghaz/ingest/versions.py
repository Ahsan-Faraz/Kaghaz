"""Finance Act amendment linking and section versioning.

FBR publishes a consolidated edition of each law after every Finance Act. An edition is the law
from its ``effective_from`` date until the next edition of the same law starts. Finance Acts are
versioned the same way, so each one belongs to the year it introduced.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from uuid import UUID

import structlog
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import DocumentKind
from kaghaz.core.types import TaxYear
from kaghaz.db.models import Chunk, Document
from kaghaz.ingest.amendments import ActPassage, Amendment, law_code, parse_amendments

log = structlog.get_logger(__name__)
_FINANCE_ACT = "finance-act"


@dataclass(frozen=True, slots=True)
class Edition:
    """One dated version of a law."""

    document_id: UUID
    law: str
    effective_from: date
    effective_to: date | None = None  # None: still in force

    @property
    def tax_years(self) -> tuple[int, int | None]:
        """First and last tax year this edition applies to."""
        last = TaxYear.containing(self.effective_to).value if self.effective_to else None
        return TaxYear.containing(self.effective_from).value, last


def close_editions(editions: Sequence[Edition]) -> list[Edition]:
    """End each edition the day before the next edition of the same law begins."""
    by_law: dict[str, list[Edition]] = defaultdict(list)
    for edition in sorted(editions, key=lambda e: e.effective_from):
        by_law[edition.law].append(edition)
    closed = []
    for versions in by_law.values():
        for current, following in zip(versions, [*versions[1:], None], strict=True):
            end = following.effective_from - timedelta(days=1) if following else None
            closed.append(Edition(current.document_id, current.law, current.effective_from, end))
    return closed


async def apply_versions(session: AsyncSession) -> dict[UUID, int]:
    """Set tax years on every dated public passage and link the Acts that amended it.

    Safe to repeat: everything is recomputed. Documents without ``effective_from`` stay undated
    and are never returned for a tax-year question.

    Returns:
        Number of passages marked as later amended, per document.
    """
    editions = close_editions(await _dated_documents(session))
    for edition in editions:
        first, last = edition.tax_years
        period = {"effective_from": edition.effective_from, "effective_to": edition.effective_to}
        await session.execute(
            update(Document).where(Document.id == edition.document_id).values(**period)
        )
        await session.execute(
            update(Chunk)
            .where(Chunk.document_id == edition.document_id)
            .values(**period, tax_year_from=first, tax_year_to=last, amended_by=[])
        )
    marked: dict[UUID, int] = defaultdict(int)
    for act in (e for e in editions if e.law == _FINANCE_ACT):
        for document_id, count in (await _link_act(session, act, editions)).items():
            marked[document_id] += count
    await session.commit()
    log.info("versions_applied", editions=len(editions), amended_chunks=sum(marked.values()))
    return dict(marked)


async def _dated_documents(session: AsyncSession) -> list[Edition]:
    stmt = select(Document).where(
        Document.tenant_id.is_(None), Document.effective_from.is_not(None)
    )
    return [
        Edition(
            d.id,
            _FINANCE_ACT if d.kind == DocumentKind.FINANCE_ACT.value else law_code(d.title),
            d.effective_from,
        )
        for d in await session.scalars(stmt)
        if d.effective_from is not None
    ]


async def _link_act(
    session: AsyncSession, act: Edition, editions: Sequence[Edition]
) -> dict[UUID, int]:
    """Point the passages an Act changed, in the edition it replaced, at its instructions."""
    stmt = (
        select(Chunk.id, Chunk.hierarchy, Chunk.text)
        .where(Chunk.document_id == act.document_id)
        .order_by(Chunk.chunk_no)
    )
    passages = [
        ActPassage(row.id, row.hierarchy.get("section_title", ""), row.text.partition("\n")[2])
        for row in await session.execute(stmt)
    ]
    replaced = {
        e.law: e.document_id
        for e in editions
        if e.effective_to is not None and e.effective_to == act.effective_from - timedelta(days=1)
    }
    sources: dict[tuple[UUID, tuple[tuple[str, str], ...]], list[UUID]] = defaultdict(list)
    for change in most_specific(parse_amendments(passages)):
        if change.law_code in replaced:
            sources[replaced[change.law_code], change.place].append(change.chunk_id)
    counts: dict[UUID, int] = defaultdict(int)
    for (document_id, place), act_chunks in sources.items():
        where = [Chunk.document_id == document_id, Chunk.hierarchy.contains(dict(place))]
        if "schedule" not in dict(place):  # paragraph 7E of a schedule is not section 7E
            where.append(~Chunk.hierarchy.has_key("schedule"))
        result = await session.scalars(
            update(Chunk)
            .where(*where)
            .values(amended_by=Chunk.amended_by.op("||")(act_chunks))
            .returning(Chunk.id)
        )
        counts[document_id] += len(result.all())
    return counts


def most_specific(amendments: Sequence[Amendment]) -> list[Amendment]:
    """Drop "First Schedule" when the same Act goes on to name the Part or Division it means."""
    places = {(a.law_code, a.place) for a in amendments}
    return [
        a
        for a in amendments
        if not any(
            law == a.law_code and len(place) > len(a.place) and place[: len(a.place)] == a.place
            for law, place in places
        )
    ]
