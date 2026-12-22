"""Answer, Claim and retrieval result models."""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from kaghaz.core.types import TaxYear


@dataclass(frozen=True, slots=True)
class SearchScope:
    """What a search may return, on top of what row-level security allows.

    With a tax year, only law in force for that year is returned. Law without a known period is
    then left out (it could be the wrong version); a tenant's own documents always stay in.
    """

    tax_year: TaxYear | None = None
    document_ids: Sequence[UUID] | None = None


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
    source_version: str | None = None
    tax_year_from: int | None = None
    tax_year_to: int | None = None  # None: still in force
    amended_by: tuple[UUID, ...] = ()  # Finance Act chunks that later changed this place
