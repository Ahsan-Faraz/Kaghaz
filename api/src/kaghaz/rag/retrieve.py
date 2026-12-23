"""Vector and BM25 candidate retrieval from Postgres.

Row-level security on the session decides which rows are visible: the public corpus plus the
current tenant's own chunks.
"""

import re
from collections.abc import Sequence

from sqlalchemy import ColumnElement, Integer, and_, bindparam, or_, select, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.types import Uuid

from kaghaz.db.models import Chunk, Document
from kaghaz.rag.schemas import LineBox, RetrievedChunk, SearchScope

MAX_CANDIDATES = 200
EVERYTHING = SearchScope()
_BM25_K1 = 1.2  # standard values; not tuned on the golden set
_BM25_B = 0.75

# Matches a number only after a section word: Sec. 236K, u/s 122, rule 44, dafa 114, دفعہ 114.
_SECTION_REFERENCE = re.compile(
    r"(?:\b(?:sections?|sec|rules?|u/s|dafa)\b\.?|دفعہ)\s*(\d{1,3}[A-Z]{0,3})\b", re.IGNORECASE
)

# Postgres' ts_rank ignores how rare a word is, so BM25 is computed here from the tsvector.
# Every count runs under RLS: a tenant's scores never depend on another tenant's text.
_BM25_SQL = text("""
WITH terms AS (
    SELECT lexeme, quote_literal(lexeme)::tsquery AS query
    FROM unnest(to_tsvector('english', :question))
), stats AS (
    SELECT count(*)::float AS n, avg(token_count)::float AS avg_len FROM chunks
), postings AS (
    SELECT c.id, t.lexeme, c.token_count::float AS len,
           (SELECT cardinality(u.positions) FROM unnest(c.tsv) u WHERE u.lexeme = t.lexeme) AS tf
    FROM terms t JOIN chunks c ON c.tsv @@ t.query
), rarity AS (
    SELECT p.lexeme, ln(1 + (s.n - count(*) + 0.5) / (count(*) + 0.5)) AS idf
    FROM postings p CROSS JOIN stats s GROUP BY p.lexeme, s.n
)
SELECT p.id,
       sum(r.idf * p.tf * (:k1 + 1) / (p.tf + :k1 * (1 - :b + :b * p.len / s.avg_len))) AS score
FROM postings p JOIN rarity r USING (lexeme) CROSS JOIN stats s
WHERE p.id IN (
    SELECT id FROM chunks
    WHERE (CAST(:document_ids AS uuid[]) IS NULL OR document_id = ANY(:document_ids))
      AND (NOT CAST(:public_only AS boolean) OR tenant_id IS NULL)
      AND (CAST(:tax_year AS int) IS NULL OR tenant_id IS NOT NULL
           OR (tax_year_from <= :tax_year AND coalesce(tax_year_to, :tax_year) >= :tax_year))
)
GROUP BY p.id
ORDER BY score DESC, p.id
LIMIT :limit
""").bindparams(
    bindparam("document_ids", type_=ARRAY(Uuid())), bindparam("tax_year", type_=Integer())
)


async def vector_search(
    session: AsyncSession,
    query_vector: Sequence[float],
    *,
    model_id: str,
    limit: int = 50,
    scope: SearchScope = EVERYTHING,
) -> list[RetrievedChunk]:
    """Nearest chunks by cosine similarity.

    Args:
        session: Scoped session (RLS applies).
        query_vector: Unit-length query embedding.
        model_id: Only compare with vectors made by this model.
        limit: Number of results (1 to 200).
        scope: Tax year and documents to search.

    Returns:
        Results, most similar first.

    Raises:
        ValueError: If ``limit`` is out of range.
    """
    _check_limit(limit)
    # Filters (RLS, document) apply after the index scan; iterative scans keep going until
    # `limit` rows pass them. Transaction-local, so pooled connections are unaffected.
    await session.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
    await session.execute(
        text("SELECT set_config('hnsw.ef_search', :ef, true)"), {"ef": str(max(limit, 100))}
    )
    distance = Chunk.embedding.cosine_distance(list(query_vector))
    stmt = (
        select(Chunk, Document.title, distance.label("distance"))
        .join(Document, Document.id == Chunk.document_id)
        .where(Chunk.embedding_model == model_id, *within(scope))
        .order_by(distance)
        .limit(limit)
    )
    return [
        to_result(chunk, title, 1.0 - float(dist))
        for chunk, title, dist in (await session.execute(stmt)).all()
    ]


async def keyword_search(
    session: AsyncSession,
    question: str,
    *,
    limit: int = 50,
    scope: SearchScope = EVERYTHING,
) -> list[RetrievedChunk]:
    """Chunks ranked by BM25: strong on exact legal terms and SRO numbers.

    A section number alone is not enough: passages that cite a section often score above the
    section itself. ``section_search`` covers that.

    Any matching word counts (OR), so extra words in a question never empty the result.

    Args:
        session: Scoped session (RLS applies).
        question: Plain text; it is never parsed as search syntax.
        limit: Number of results (1 to 200).
        scope: Tax year and documents to search.

    Returns:
        Results, best first; empty when no word matches.

    Raises:
        ValueError: If ``limit`` is out of range.
    """
    _check_limit(limit)
    params = {
        "question": question,
        "k1": _BM25_K1,
        "b": _BM25_B,
        "limit": limit,
        "document_ids": list(scope.document_ids) if scope.document_ids is not None else None,
        "tax_year": scope.tax_year.value if scope.tax_year else None,
        "public_only": scope.public_only,
    }
    scores = {row.id: float(row.score) for row in await session.execute(_BM25_SQL, params)}
    stmt = (
        select(Chunk, Document.title)
        .join(Document, Document.id == Chunk.document_id)
        .where(Chunk.id.in_(scores))
    )
    found = {chunk.id: (chunk, title) for chunk, title in (await session.execute(stmt)).all()}
    return [to_result(*found[chunk_id], score) for chunk_id, score in scores.items()]


def section_numbers(question: str) -> list[str]:
    """Section or rule numbers named in a question, for example ``["236K"]``."""
    return list(dict.fromkeys(n.upper() for n in _SECTION_REFERENCE.findall(question)))


async def section_search(
    session: AsyncSession,
    question: str,
    query_vector: Sequence[float],
    *,
    model_id: str,
    limit: int = 50,
    scope: SearchScope = EVERYTHING,
) -> list[RetrievedChunk]:
    """Chunks of the sections a question names, closest in meaning first.

    Several laws can share a section number, so the vector decides between them.

    Returns:
        Results, best first; empty when the question names no section.

    Raises:
        ValueError: If ``limit`` is out of range.
    """
    _check_limit(limit)
    numbers = section_numbers(question)
    if not numbers:
        return []
    distance = Chunk.embedding.cosine_distance(list(query_vector))
    stmt = (
        select(Chunk, Document.title, distance)
        .join(Document, Document.id == Chunk.document_id)
        .where(
            Chunk.hierarchy["section"].astext.in_(numbers),
            ~Chunk.hierarchy.has_key("schedule"),  # a schedule paragraph is not a section
            Chunk.embedding_model == model_id,
            *within(scope),
        )
        .order_by(distance)
        .limit(limit)
    )
    return [
        to_result(chunk, title, 1.0 - float(dist))
        for chunk, title, dist in (await session.execute(stmt)).all()
    ]


def _check_limit(limit: int) -> None:
    if not 1 <= limit <= MAX_CANDIDATES:
        raise ValueError(f"limit must be between 1 and {MAX_CANDIDATES}")


def within(scope: SearchScope) -> list[ColumnElement[bool]]:
    """Conditions that keep a query inside the scope."""
    conditions: list[ColumnElement[bool]] = []
    if scope.document_ids is not None:
        conditions.append(Chunk.document_id.in_(scope.document_ids))
    if scope.public_only:
        conditions.append(Chunk.tenant_id.is_(None))
    if scope.tax_year is not None:
        year = scope.tax_year.value
        in_force = and_(
            Chunk.tax_year_from <= year,
            or_(Chunk.tax_year_to.is_(None), Chunk.tax_year_to >= year),
        )
        conditions.append(or_(Chunk.tenant_id.is_not(None), in_force))
    return conditions


def to_result(chunk: Chunk, title: str, score: float) -> RetrievedChunk:
    """A database row as a search result."""
    return RetrievedChunk(
        chunk_id=chunk.id,
        document_id=chunk.document_id,
        document_title=title,
        hierarchy=chunk.hierarchy,
        text=chunk.text,
        page_start=chunk.page_start,
        page_end=chunk.page_end,
        score=score,
        source_version=chunk.source_version,
        tax_year_from=chunk.tax_year_from,
        tax_year_to=chunk.tax_year_to,
        amended_by=tuple(chunk.amended_by),
        line_boxes=tuple(LineBox(b["page"], tuple(b["bbox"])) for b in chunk.bboxes),
    )
