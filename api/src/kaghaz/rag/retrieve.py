"""Vector and BM25 candidate retrieval from Postgres.

Row-level security on the session decides which rows are visible: the public corpus plus the
current tenant's own chunks.
"""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.db.models import Chunk, Document
from kaghaz.rag.schemas import RetrievedChunk

MAX_CANDIDATES = 200


async def vector_search(
    session: AsyncSession,
    query_vector: Sequence[float],
    *,
    model_id: str,
    limit: int = 50,
    document_ids: Sequence[UUID] | None = None,
) -> list[RetrievedChunk]:
    """Nearest chunks by cosine similarity.

    Args:
        session: Scoped session (RLS applies).
        query_vector: Unit-length query embedding.
        model_id: Only compare with vectors made by this model.
        limit: Number of results (1 to 200).
        document_ids: Restrict to these documents, or ``None`` for everything visible.

    Returns:
        Results, most similar first.

    Raises:
        ValueError: If ``limit`` is out of range.
    """
    if not 1 <= limit <= MAX_CANDIDATES:
        raise ValueError(f"limit must be between 1 and {MAX_CANDIDATES}")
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
        .where(Chunk.embedding_model == model_id)
        .order_by(distance)
        .limit(limit)
    )
    if document_ids is not None:
        stmt = stmt.where(Chunk.document_id.in_(document_ids))
    return [
        RetrievedChunk(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            document_title=title,
            hierarchy=chunk.hierarchy,
            text=chunk.text,
            page_start=chunk.page_start,
            page_end=chunk.page_end,
            score=1.0 - float(dist),
        )
        for chunk, title, dist in (await session.execute(stmt)).all()
    ]
