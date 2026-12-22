"""Answer, Claim and retrieval result models."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    """A passage returned by a retriever, best first."""

    chunk_id: UUID
    document_id: UUID
    document_title: str
    hierarchy: dict[str, str]
    text: str
    page_start: int
    page_end: int
    score: float  # scale depends on the stage: cosine, BM25, RRF or reranker probability
