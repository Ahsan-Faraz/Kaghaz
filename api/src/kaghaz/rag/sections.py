"""Fetch sections of the law by number, for documents that name them exactly."""

import re
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.types import TaxYear
from kaghaz.db.models import Chunk, Document
from kaghaz.rag.retrieve import to_result, within
from kaghaz.rag.schemas import RetrievedChunk, SearchScope

SECTION = re.compile(r"(?P<section>\d{1,3}[A-Z]{0,3})(?:\s*\((?P<subsection>\d{1,2}[A-Z]{0,2})\))?")


async def get_sections(
    session: AsyncSession, law: str, references: Sequence[str], *, year: TaxYear
) -> list[RetrievedChunk]:
    """The passage of published law behind each reference, in the edition for a tax year.

    Args:
        session: Scoped session; only published law is returned.
        law: Start of the law's title, for example ``"Income Tax Ordinance"``.
        references: Section references such as ``"122(9)"`` or ``"176"``.
        year: The edition to read.

    Returns:
        At most one passage per reference, in the same order, without repeats. A reference that
        is not in the stored law is left out.
    """
    wanted = [match for r in references if (match := SECTION.match(r.strip()))]
    if not wanted:
        return []
    stmt = (
        select(Chunk, Document.title)
        .join(Document, Document.id == Chunk.document_id)
        .where(
            Document.title.startswith(law, autoescape=True),
            Chunk.hierarchy["section"].astext.in_({m["section"] for m in wanted}),
            ~Chunk.hierarchy.has_key("schedule"),
            *within(SearchScope(tax_year=year, public_only=True)),
        )
        .order_by(Chunk.chunk_no)
    )
    rows = [(chunk, title) for chunk, title in (await session.execute(stmt)).all()]
    found: dict[str, RetrievedChunk] = {}
    for match in wanted:
        parts = [r for r in rows if r[0].hierarchy.get("section") == match["section"]]
        if parts:
            chunk, title = _holding(parts, match["subsection"])
            found.setdefault(str(chunk.id), to_result(chunk, title, 1.0))
    return list(found.values())


async def get_section_parts(
    session: AsyncSession, law: str, reference: str, *, year: TaxYear, limit: int = 4
) -> list[RetrievedChunk]:
    """A whole section in reading order, or only the part that holds a named subsection.

    Args:
        session: Scoped session; only published law is returned.
        law: Start of the law's title, for example ``"Income Tax Ordinance"``.
        reference: ``"153"`` or ``"153(1)"``.
        year: The edition to read.
        limit: Most passages to return; long sections have more.
    """
    match = SECTION.fullmatch(reference.strip().upper())
    if match is None:
        return []
    if match["subsection"]:
        return await get_sections(session, law, [match[0]], year=year)
    stmt = (
        select(Chunk, Document.title)
        .join(Document, Document.id == Chunk.document_id)
        .where(
            Document.title.startswith(law, autoescape=True),
            Chunk.hierarchy["section"].astext == match["section"],
            ~Chunk.hierarchy.has_key("schedule"),
            *within(SearchScope(tax_year=year, public_only=True)),
        )
        .order_by(Chunk.chunk_no)
        .limit(limit)
    )
    return [to_result(chunk, title, 1.0) for chunk, title in (await session.execute(stmt)).all()]


def _holding(parts: Sequence[tuple[Chunk, str]], subsection: str | None) -> tuple[Chunk, str]:
    """The part where a subsection starts; small subsections share a passage. Else the first."""
    if subsection:
        starts = re.compile(rf"(?:^|[—–.-]\s*)\({re.escape(subsection)}\)", re.MULTILINE)
        for part in parts:
            if starts.search(part[0].text):
                return part
    return parts[0]
