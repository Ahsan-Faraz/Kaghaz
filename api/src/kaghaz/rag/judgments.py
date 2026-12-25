"""Search court judgments: published ones and the tenant's own case files.

Returns passages of the judgments themselves. No model writes about a case, so nothing here can
misstate what a court decided. Row-level security decides which rows are visible.
"""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Select, func, literal, select, text, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import CaseTopic, Court
from kaghaz.db.models import Document, Judgment, JudgmentPassage
from kaghaz.ml.embedder import Embedder
from kaghaz.rag.schemas import LineBox

_BM25_K1, _BM25_B = 1.2, 0.75
_RRF_K = 60
_CANDIDATES = 50
_PASSAGES_PER_CASE = 3
_DECIDED = func.coalesce(Judgment.decided_on, date.min)

# As for the law, but over the judgments' own table. Every count runs under RLS.
_BM25_SQL = text("""
WITH terms AS (
    SELECT lexeme, quote_literal(lexeme)::tsquery AS query
    FROM unnest(to_tsvector('english', :question))
), stats AS (
    SELECT count(*)::float AS n, avg(token_count)::float AS avg_len FROM judgment_passages
), postings AS (
    SELECT p.id, p.document_id, t.lexeme, p.token_count::float AS len,
           (SELECT cardinality(u.positions) FROM unnest(p.tsv) u WHERE u.lexeme = t.lexeme) AS tf
    FROM terms t JOIN judgment_passages p ON p.tsv @@ t.query
), rarity AS (
    SELECT p.lexeme, ln(1 + (s.n - count(*) + 0.5) / (count(*) + 0.5)) AS idf
    FROM postings p CROSS JOIN stats s GROUP BY p.lexeme, s.n
)
SELECT p.id,
       sum(r.idf * p.tf * (:k1 + 1) / (p.tf + :k1 * (1 - :b + :b * p.len / s.avg_len))) AS score
FROM postings p JOIN rarity r USING (lexeme) CROSS JOIN stats s
WHERE p.document_id = ANY(:document_ids)
GROUP BY p.id
ORDER BY score DESC, p.id
LIMIT :limit
""")


@dataclass(frozen=True, slots=True)
class CaseFilter:
    """Which judgments to look at. Empty fields do not limit."""

    court: Court | None = None
    topic: CaseTopic | None = None
    section: str | None = None  # base number, for example "122" or "7E"
    own_only: bool = False
    published_only: bool = False


@dataclass(frozen=True, slots=True)
class CasePassageHit:
    """A passage that matches, with where it is printed."""

    passage_id: UUID
    paragraph: str | None
    text: str
    page_start: int
    page_end: int
    line_boxes: tuple[LineBox, ...]


@dataclass(frozen=True, slots=True)
class CaseHit:
    """A judgment with its best passages (none when only filters were used)."""

    judgment: Judgment
    document: Document
    passages: tuple[CasePassageHit, ...] = field(default=())


async def list_cases(
    session: AsyncSession, chosen: CaseFilter, *, limit: int, after: UUID | None = None
) -> list[CaseHit]:
    """Judgments that pass the filter, newest decision first, undated ones last.

    Args:
        session: Scoped session (RLS applies).
        chosen: Filters.
        limit: Number of judgments.
        after: Document id of the last judgment already shown.
    """
    stmt = _cases(chosen).order_by(_DECIDED.desc(), Judgment.document_id.desc()).limit(limit)
    if after is not None:
        last = select(_DECIDED).where(Judgment.document_id == after).scalar_subquery()
        stmt = stmt.where(tuple_(_DECIDED, Judgment.document_id) < tuple_(last, literal(after)))
    return [CaseHit(row[0], row[1]) for row in (await session.execute(stmt)).all()]


async def get_case(session: AsyncSession, document_id: UUID) -> CaseHit | None:
    """One visible judgment, or None."""
    stmt = (
        select(Judgment, Document)
        .join(Document, Document.id == Judgment.document_id)
        .where(Judgment.document_id == document_id)
    )
    row = (await session.execute(stmt)).first()
    return CaseHit(row[0], row[1]) if row else None


async def search_cases(
    session: AsyncSession,
    question: str,
    embedder: Embedder,
    chosen: CaseFilter,
    *,
    limit: int,
) -> list[CaseHit]:
    """Judgments whose passages match the question best.

    A case ranks by its best passage: one paragraph that decides the point matters more than many
    that mention it.

    Args:
        session: Scoped session (RLS applies).
        question: Plain text; never parsed as search syntax.
        embedder: Loaded search model.
        chosen: Filters, applied before the search.
        limit: Number of judgments.
    """
    rows = (await session.execute(_cases(chosen))).all()
    cases = {row[1].id: (row[0], row[1]) for row in rows}
    if not cases:
        return []
    [vector] = await asyncio.to_thread(embedder.embed, [question])
    rankings = [
        await _nearest(session, vector, embedder.model_id, list(cases)),
        await _keyword(session, question, list(cases)),
    ]
    scores: dict[UUID, float] = {}
    for ranking in rankings:
        for rank, passage_id in enumerate(ranking, start=1):
            scores[passage_id] = scores.get(passage_id, 0.0) + 1 / (_RRF_K + rank)
    best = sorted(scores, key=lambda passage_id: scores[passage_id], reverse=True)

    stmt = select(JudgmentPassage).where(JudgmentPassage.id.in_(best))
    found = {passage.id: passage for passage in await session.scalars(stmt)}
    grouped: dict[UUID, list[CasePassageHit]] = {}
    for passage_id in best:
        passage = found[passage_id]
        grouped.setdefault(passage.document_id, []).append(_to_hit(passage))
    return [
        CaseHit(*cases[document_id], passages=tuple(passages[:_PASSAGES_PER_CASE]))
        for document_id, passages in list(grouped.items())[:limit]
    ]


def _cases(chosen: CaseFilter) -> Select[Judgment, Document]:
    return (
        select(Judgment, Document)
        .join(Document, Document.id == Judgment.document_id)
        .where(Document.indexed_at.is_not(None), *_conditions(chosen))
    )


def _conditions(chosen: CaseFilter) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if chosen.court:
        conditions.append(Judgment.court == chosen.court.value)
    if chosen.topic:
        conditions.append(Judgment.topics.contains([chosen.topic.value]))
    if chosen.section:
        conditions.append(Judgment.sections.contains([{"number": chosen.section}]))
    if chosen.own_only:
        conditions.append(Judgment.tenant_id.is_not(None))
    if chosen.published_only:
        conditions.append(Judgment.tenant_id.is_(None))
    return conditions


async def _nearest(
    session: AsyncSession, vector: Sequence[float], model_id: str, document_ids: list[UUID]
) -> list[UUID]:
    await session.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
    stmt = (
        select(JudgmentPassage.id)
        .where(
            JudgmentPassage.embedding_model == model_id,
            JudgmentPassage.document_id.in_(document_ids),
        )
        .order_by(JudgmentPassage.embedding.cosine_distance(list(vector)))
        .limit(_CANDIDATES)
    )
    return list(await session.scalars(stmt))


async def _keyword(session: AsyncSession, question: str, document_ids: list[UUID]) -> list[UUID]:
    params: dict[str, Any] = {
        "question": question,
        "k1": _BM25_K1,
        "b": _BM25_B,
        "document_ids": document_ids,
        "limit": _CANDIDATES,
    }
    return [row.id for row in await session.execute(_BM25_SQL, params)]


def _to_hit(passage: JudgmentPassage) -> CasePassageHit:
    return CasePassageHit(
        passage_id=passage.id,
        paragraph=passage.paragraph,
        text=passage.text.partition("\n")[2],  # without the name of the case
        page_start=passage.page_start,
        page_end=passage.page_end,
        line_boxes=tuple(LineBox(b["page"], tuple(b["bbox"])) for b in passage.bboxes),
    )
