"""Answer, Claim and retrieval result models."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from kaghaz.core.types import TaxYear
from kaghaz.llm.adapter import Usage
from kaghaz.rag.facts import FactNeeded
from kaghaz.rag.language import Language


@dataclass(frozen=True, slots=True)
class SearchText:
    """What to search for: the question as asked and, if it was not English, its translation."""

    original: str
    english: str | None = None

    @property
    def best(self) -> str:
        """The wording closest to the law's own: used to rank passages."""
        return self.english or self.original


@dataclass(frozen=True, slots=True)
class SearchScope:
    """What a search may return, on top of what row-level security allows.

    With a tax year, only law in force for that year is returned. Law without a known period is
    then left out (it could be the wrong version); a tenant's own documents always stay in.
    """

    tax_year: TaxYear | None = None
    document_ids: Sequence[UUID] | None = None
    public_only: bool = False  # leave out the tenant's own uploads


@dataclass(frozen=True, slots=True)
class LineBox:
    """One printed line of a passage: page number and top-left-origin box in PDF points."""

    page: int
    bbox: tuple[float, float, float, float]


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
    line_boxes: tuple[LineBox, ...] = ()  # where the passage is printed, for highlighting


class DraftClaim(BaseModel):
    """One sentence written by the model, before checking."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str = Field(min_length=1)
    citations: list[int]


class DraftAnswer(BaseModel):
    """What the model must return. The tax year is not asked for: the search already fixed it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    claims: list[DraftClaim]
    insufficient_evidence: bool
    clarifying_question: str | None


class Verdict(StrEnum):
    """How well the cited passages support a claim."""

    SUPPORTED = "supported"
    PARTIAL = "partial"
    UNSUPPORTED = "unsupported"
    OFF_TOPIC = "off_topic"  # about another tax, person or transaction than the question


@dataclass(frozen=True, slots=True)
class CheckedClaim:
    """A claim with its verdict."""

    text: str
    citations: tuple[int, ...]  # 1-based numbers of the sources given to the model
    verdict: Verdict
    reason: str  # the quoted evidence, or why the claim failed
    condition: str | None = None  # a limit the claim leaves out, shown next to it


class RefusalReason(StrEnum):
    """Why there is no answer."""

    NO_LAW_FOR_YEAR = "no_law_for_year"
    NOTHING_RELEVANT = "nothing_relevant"
    NOT_IN_SOURCES = "not_in_sources"  # the model found no answer in the passages
    NOT_SUPPORTED = "not_supported"  # an answer was written but failed the check


@dataclass(frozen=True, slots=True)
class GroundedAnswer:
    """A checked answer, a question for a missing fact, or a refusal."""

    question: str  # identifiers masked
    language: Language
    tax_year: TaxYear
    tax_year_assumed: bool
    sources: tuple[RetrievedChunk, ...]  # citation n is sources[n - 1]
    claims: tuple[CheckedClaim, ...]  # shown to the user; empty when refused
    removed: tuple[CheckedClaim, ...]  # failed the check: for evaluation, never shown
    refusal: RefusalReason | None = None
    clarifying_question: str | None = None
    needs: FactNeeded | None = None  # a fact to ask for; then there are no claims yet
    usage: Usage = field(default_factory=Usage)
