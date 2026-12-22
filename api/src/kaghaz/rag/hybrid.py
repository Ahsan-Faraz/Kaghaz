"""Reciprocal Rank Fusion of vector and keyword results."""

from collections.abc import Sequence
from dataclasses import replace
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.rag.retrieve import keyword_search, section_search, vector_search
from kaghaz.rag.schemas import RetrievedChunk

RRF_K = 60


def fuse(
    rankings: Sequence[Sequence[RetrievedChunk]], *, limit: int, k: int = RRF_K
) -> list[RetrievedChunk]:
    """Merge rankings by summing ``1 / (k + rank)``.

    Only ranks are used, because cosine and BM25 scores are not on comparable scales.

    Args:
        rankings: Result lists, each best first.
        limit: Number of results to return.
        k: Damping constant; larger values flatten the advantage of top ranks.

    Returns:
        Unique chunks, best first, with the fused score.
    """
    scores: dict[UUID, float] = {}
    chunks: dict[UUID, RetrievedChunk] = {}
    for ranking in rankings:
        for rank, hit in enumerate(ranking, start=1):
            scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + 1 / (k + rank)
            chunks.setdefault(hit.chunk_id, hit)
    best = sorted(scores, key=lambda chunk_id: scores[chunk_id], reverse=True)[:limit]
    return [replace(chunks[chunk_id], score=scores[chunk_id]) for chunk_id in best]


async def hybrid_search(
    session: AsyncSession,
    question: str,
    query_vector: Sequence[float],
    *,
    model_id: str,
    limit: int = 50,
    candidates: int = 50,
    document_ids: Sequence[UUID] | None = None,
) -> list[RetrievedChunk]:
    """Vector, keyword and named-section search over the same visible chunks, fused by rank."""
    vector = await vector_search(
        session, query_vector, model_id=model_id, limit=candidates, document_ids=document_ids
    )
    keyword = await keyword_search(session, question, limit=candidates, document_ids=document_ids)
    named = await section_search(
        session,
        question,
        query_vector,
        model_id=model_id,
        limit=candidates,
        document_ids=document_ids,
    )
    return fuse([vector, keyword, named], limit=limit)
