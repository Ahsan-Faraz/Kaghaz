"""Reciprocal Rank Fusion of vector and keyword results."""

import asyncio
from collections.abc import Sequence
from dataclasses import replace
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.ml.embedder import Embedder
from kaghaz.rag.retrieve import EVERYTHING, keyword_search, section_search, vector_search
from kaghaz.rag.schemas import RetrievedChunk, SearchScope, SearchText

RRF_K = 60
SEARCH_DEPTH = 50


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
    candidates: int = SEARCH_DEPTH,
    scope: SearchScope = EVERYTHING,
) -> list[RetrievedChunk]:
    """Vector, keyword and named-section search over the same visible chunks, fused by rank."""
    rankings = await _rankings(
        session,
        question,
        query_vector,
        model_id=model_id,
        candidates=candidates,
        scope=scope,
    )
    return fuse(rankings, limit=limit)


async def search_candidates(
    session: AsyncSession,
    search: SearchText,
    embedder: Embedder,
    *,
    limit: int = 50,
    scope: SearchScope = EVERYTHING,
    depth: int = SEARCH_DEPTH,
) -> list[RetrievedChunk]:
    """Hybrid search with the question as asked and, if there is one, its English version.

    The original stays in the search because a rewrite can lose a word that matters. Every ranking
    is read to ``depth`` however few results are wanted: a passage that several rankings put at
    place 40 can still belong in the best 25.
    """
    texts = [t for t in (search.original, search.english) if t]
    vectors = await asyncio.to_thread(embedder.embed, texts)
    rankings: list[Sequence[RetrievedChunk]] = []
    for text, vector in zip(texts, vectors, strict=True):
        rankings += await _rankings(
            session, text, vector, model_id=embedder.model_id, candidates=depth, scope=scope
        )
    return fuse(rankings, limit=limit)


async def _rankings(
    session: AsyncSession,
    question: str,
    query_vector: Sequence[float],
    *,
    model_id: str,
    candidates: int,
    scope: SearchScope,
) -> list[list[RetrievedChunk]]:
    vector = await vector_search(
        session, query_vector, model_id=model_id, limit=candidates, scope=scope
    )
    keyword = await keyword_search(session, question, limit=candidates, scope=scope)
    named = await section_search(
        session,
        question,
        query_vector,
        model_id=model_id,
        limit=candidates,
        scope=scope,
    )
    return [vector, keyword, named]
