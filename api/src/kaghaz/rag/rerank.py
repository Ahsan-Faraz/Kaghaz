"""Cross-encoder reranking of retrieved candidates."""

import asyncio
from collections.abc import Sequence
from dataclasses import replace

from kaghaz.ml.reranker import Reranker
from kaghaz.rag.schemas import RetrievedChunk


async def rerank(
    question: str,
    candidates: Sequence[RetrievedChunk],
    reranker: Reranker,
    *,
    limit: int = 8,
    min_score: float = 0.0,
) -> list[RetrievedChunk]:
    """Reorder candidates by reading each one together with the question.

    Args:
        question: The user's question.
        candidates: Retrieved chunks, best first.
        reranker: Loaded cross-encoder.
        limit: Number of results to keep.
        min_score: Drop candidates below this score. 0 keeps all, and is the default: on the
            golden set no cut-off separates questions to refuse from Roman Urdu ones to answer.

    Returns:
        The best candidates with the reranker's score; ties keep retrieval order.
    """
    scores = await asyncio.to_thread(reranker.score, question, [c.text for c in candidates])
    scored = [replace(c, score=s) for c, s in zip(candidates, scores, strict=True)]
    kept = [c for c in scored if c.score >= min_score]
    return sorted(kept, key=lambda c: c.score, reverse=True)[:limit]
