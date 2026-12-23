"""Follow a section to the rate table it names.

Tax sections rarely contain their own rate: they say "at the rate specified in Division X of Part
IV of the First Schedule". Search often finds only the section, so the table is fetched by address.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.db.models import Chunk, Document
from kaghaz.rag.retrieve import to_result, within
from kaghaz.rag.schemas import RetrievedChunk, SearchScope

_ROMAN = r"[IVXLl1]+[A-Z]{0,2}"
# The text comes from PDFs: "ofPart III ofthe", "Part- I" and "Part 1" all occur.
_TABLE = re.compile(
    rf"Division\s+(?P<first>{_ROMAN})(?:\s*(?:or|and|,)\s*(?:Division\s+)?(?P<second>{_ROMAN}))?"
    rf"\s*,?\s*(?:of\s*)?Part\s*-?\s*(?P<part>[IVXl1]+)\s*,?\s*of\s*(?:the\s*)?First\s+Schedule"
)


@dataclass(frozen=True, slots=True)
class TableAddress:
    """A division of the First Schedule in one document (one edition of the law)."""

    document_id: UUID
    part: str
    division: str


def tables_named_in(source: RetrievedChunk) -> list[TableAddress]:
    """First Schedule tables a section points to, in the order it names them.

    Schedule passages are skipped: they are tables themselves and mention others in passing.
    """
    if "schedule" in source.hierarchy:
        return []
    found = [
        TableAddress(source.document_id, _roman(match["part"]), _roman(division))
        for match in _TABLE.finditer(source.text)
        for division in (match["first"], match["second"])
        if division
    ]
    return list(dict.fromkeys(found))


def _roman(written: str) -> str:
    return written.replace("l", "I").replace("1", "I")


async def add_rate_tables(
    session: AsyncSession,
    sources: Sequence[RetrievedChunk],
    ranked: Sequence[RetrievedChunk],
    *,
    scope: SearchScope,
    limit: int = 3,
) -> list[RetrievedChunk]:
    """Put the rate tables named by the best sources right after the section that names them.

    Args:
        session: Scoped session (RLS applies).
        sources: The passages chosen for the answer, best first.
        ranked: Every reranked candidate, best first: decides which part of a long table to take.
        scope: The same scope as the search, so a table is never from another year.
        limit: Most passages to add. Every named table gets one before any table gets a second.

    Returns:
        The sources in the same order, with at most ``limit`` table passages added.
    """
    named = {s.chunk_id: tables_named_in(s) for s in sources}
    wanted = list(dict.fromkeys(table for tables in named.values() for table in tables))
    if not wanted:
        return list(sources)
    parts = await _fetch(session, wanted, scope)
    rank = {c.chunk_id: n for n, c in enumerate(ranked)}
    used = {s.chunk_id for s in sources}
    waiting = [
        # Stable sort: parts the reranker never saw stay in page order.
        (turn, order, table, part)
        for order, table in enumerate(wanted)
        for turn, part in enumerate(
            sorted(parts.get(table, []), key=lambda c: rank.get(c.chunk_id, len(rank)))
        )
        if part.chunk_id not in used
    ]
    waiting.sort(key=lambda w: w[:2])
    added: dict[TableAddress, list[RetrievedChunk]] = {}
    for _, _, table, part in waiting[:limit]:
        added.setdefault(table, []).append(part)
    result: list[RetrievedChunk] = []
    for source in sources:
        result.append(source)
        for table in named[source.chunk_id]:
            result.extend(added.pop(table, []))
    return result


async def _fetch(
    session: AsyncSession, tables: Sequence[TableAddress], scope: SearchScope
) -> dict[TableAddress, list[RetrievedChunk]]:
    place = Chunk.hierarchy
    stmt = (
        select(Chunk, Document.title)
        .join(Document, Document.id == Chunk.document_id)
        .where(
            place["schedule"].astext == "FIRST",
            or_(
                *(
                    and_(
                        Chunk.document_id == t.document_id,
                        place["part"].astext == t.part,
                        place["division"].astext == t.division,
                    )
                    for t in tables
                )
            ),
            *within(scope),
        )
        .order_by(Chunk.page_start, Chunk.id)
    )
    found: dict[TableAddress, list[RetrievedChunk]] = {}
    for chunk, title in (await session.execute(stmt)).all():
        address = TableAddress(
            chunk.document_id, chunk.hierarchy["part"], chunk.hierarchy["division"]
        )
        found.setdefault(address, []).append(to_result(chunk, title, 0.0))
    return found
