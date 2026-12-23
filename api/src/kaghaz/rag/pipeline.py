"""Question in, checked answer or refusal out."""

from dataclasses import dataclass, replace
from datetime import date

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.config import Settings
from kaghaz.llm.adapter import LLM, Usage
from kaghaz.ml.embedder import Embedder
from kaghaz.ml.reranker import Reranker
from kaghaz.privacy.pii import mask_identifiers
from kaghaz.rag.generate import generate_answer
from kaghaz.rag.hybrid import search_candidates
from kaghaz.rag.language import detect_language
from kaghaz.rag.refuse import clarifying_question
from kaghaz.rag.rerank import rerank
from kaghaz.rag.rewrite import SearchText, rewrite_question
from kaghaz.rag.schemas import (
    CheckedClaim,
    GroundedAnswer,
    RefusalReason,
    RetrievedChunk,
    SearchScope,
    Verdict,
)
from kaghaz.rag.timefilter import TaxYearChoice, choose_tax_year
from kaghaz.rag.verify import enough_support, verify_claims

log = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class Models:
    """The three models, each loaded once per process."""

    embedder: Embedder
    reranker: Reranker
    llm: LLM


@dataclass(frozen=True, slots=True)
class AnswerOptions:
    """Tunables (from Settings)."""

    candidates: int = 50
    sources: int = 8
    min_score: float = 0.0

    @classmethod
    def from_settings(cls, settings: Settings) -> AnswerOptions:
        """Read the tunables from the configuration."""
        return cls(settings.rerank_candidates, settings.answer_sources, settings.answer_min_score)


async def find_sources(
    session: AsyncSession,
    search: SearchText,
    models: Models,
    *,
    year: TaxYearChoice,
    options: AnswerOptions,
) -> tuple[list[RetrievedChunk], RefusalReason | None]:
    """The best passages in force for the year, or why there are none."""
    candidates = await search_candidates(
        session,
        search,
        models.embedder,
        limit=options.candidates,
        # Uploads may hold personal data and hidden instructions. Until they are masked and
        # scanned (milestones 8 and 9), no answer may put their text in front of a model.
        scope=SearchScope(tax_year=year.year, public_only=True),
    )
    # Reranking and writing can take longer than the database lets a transaction sit idle.
    await session.rollback()
    if not candidates:
        return [], RefusalReason.NO_LAW_FOR_YEAR
    sources = await rerank(
        search.best,
        candidates,
        models.reranker,
        limit=options.sources,
        min_score=options.min_score,
    )
    return sources, None if sources else RefusalReason.NOTHING_RELEVANT


async def answer_question(
    session: AsyncSession,
    question: str,
    models: Models,
    *,
    today: date,
    options: AnswerOptions,
) -> GroundedAnswer:
    """Answer from the law in force for the year asked about, or refuse.

    Args:
        session: Session scoped to the asking tenant; row-level security decides what it sees.
        question: The user's question. Identifiers are masked before any model reads it.
        models: Loaded models.
        today: Local date in Pakistan, for the current tax year.
        options: Candidate and source limits.

    Returns:
        Supported claims with citations, or a refusal with a question back to the user.

    Raises:
        UpstreamUnavailableError: The language model failed; never answered without it.
    """
    question = mask_identifiers(question)
    year = choose_tax_year(question, today=today)
    search, cost = await rewrite_question(models.llm, question)
    sources, refusal = await find_sources(session, search, models, year=year, options=options)
    if refusal:
        return refuse(question, year, refusal)
    answer = await answer_from_sources(models.llm, question, sources, year=year)
    return replace(answer, usage=answer.usage + cost)


async def answer_from_sources(
    llm: LLM, question: str, sources: list[RetrievedChunk], *, year: TaxYearChoice
) -> GroundedAnswer:
    """Write and check an answer from passages already found.

    Args:
        llm: The language model.
        question: The question, with identifiers already masked.
        sources: Passages in force for the year, best first.
        year: The tax year the passages were searched for.

    Returns:
        Supported claims with citations, or a refusal.
    """
    language = detect_language(question)
    draft, usage = await generate_answer(
        llm, question, sources, language=language, tax_year=year.year
    )
    if draft.insufficient_evidence or not draft.claims:
        return _finish(
            question,
            year,
            sources,
            refusal=RefusalReason.NOT_IN_SOURCES,
            ask=draft.clarifying_question,
            usage=usage,
        )
    checked, cost = await verify_claims(
        llm, draft.claims, sources, question=question, tax_year=year.year
    )
    refusal = None if enough_support(checked) else RefusalReason.NOT_SUPPORTED
    return _finish(question, year, sources, checked, refusal=refusal, usage=usage + cost)


def refuse(question: str, year: TaxYearChoice, reason: RefusalReason) -> GroundedAnswer:
    """A refusal before any model was asked."""
    return _finish(question, year, [], refusal=reason)


def _finish(
    question: str,
    year: TaxYearChoice,
    sources: list[RetrievedChunk],
    checked: list[CheckedClaim] | None = None,
    *,
    refusal: RefusalReason | None,
    ask: str | None = None,
    usage: Usage | None = None,
) -> GroundedAnswer:
    language = detect_language(question)
    checked = checked or []
    shown = [c for c in checked if refusal is None and c.verdict is not Verdict.UNSUPPORTED]
    log.info(
        "question_answered",
        language=language,
        tax_year=year.year.value,
        refusal=refusal.value if refusal else None,
        sources=[str(s.chunk_id) for s in sources],
        verdicts=[c.verdict.value for c in checked],
    )
    return GroundedAnswer(
        question=question,
        language=language,
        tax_year=year.year,
        tax_year_assumed=year.assumed,
        sources=tuple(sources),
        claims=tuple(shown),
        removed=tuple(c for c in checked if c not in shown),
        refusal=refusal,
        clarifying_question=clarifying_question(refusal, language, year.year, suggested=ask)
        if refusal
        else None,
        usage=usage or Usage(),
    )
