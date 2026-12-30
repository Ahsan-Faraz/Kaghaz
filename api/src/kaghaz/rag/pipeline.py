"""Question in, checked answer or refusal out."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.config import Settings
from kaghaz.core.errors import UnusableReplyError
from kaghaz.core.trace import step
from kaghaz.llm.adapter import LLM, Usage
from kaghaz.ml.embedder import Embedder
from kaghaz.ml.reranker import Reranker
from kaghaz.privacy.pii import mask_identifiers
from kaghaz.rag.facts import FactNeeded, SalaryFacts
from kaghaz.rag.generate import generate_answer
from kaghaz.rag.hybrid import search_candidates
from kaghaz.rag.language import detect_language
from kaghaz.rag.links import add_rate_tables
from kaghaz.rag.refuse import clarifying_question
from kaghaz.rag.rerank import rerank
from kaghaz.rag.rewrite import rewrite_question
from kaghaz.rag.salary import can_work_out, decide, read_facts, sources_of
from kaghaz.rag.salary_law import find_salary_law
from kaghaz.rag.schemas import (
    CheckedClaim,
    GroundedAnswer,
    RefusalReason,
    RetrievedChunk,
    SearchScope,
    SearchText,
)
from kaghaz.rag.timefilter import TaxYearChoice, choose_tax_year
from kaghaz.rag.verify import STANDING, enough_support, verify_claims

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

    candidates: int = 25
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
    # Uploads may hold personal data and hidden instructions. Until they are masked and
    # scanned (milestones 8 and 9), no answer may put their text in front of a model.
    scope = SearchScope(tax_year=year.year, public_only=True)
    with step("search", tax_year=year.year.value) as searching:
        candidates = await search_candidates(
            session, search, models.embedder, limit=options.candidates, scope=scope
        )
        searching.note(found=len(candidates))
    # Reranking and writing can take longer than the database lets a transaction sit idle.
    await session.rollback()
    if not candidates:
        return [], RefusalReason.NO_LAW_FOR_YEAR
    with step("rerank", passages=len(candidates)):
        ranked = await rerank(search.best, candidates, models.reranker, limit=options.candidates)
    with step("choose") as choosing:
        sources = await choose_sources(session, ranked, scope=scope, options=options)
        choosing.note(sources=[f"{s.chunk_id} {s.score:.3f}" for s in sources])
    await session.rollback()  # the writer is slow too
    return sources, None if sources else RefusalReason.NOTHING_RELEVANT


async def choose_sources(
    session: AsyncSession,
    ranked: list[RetrievedChunk],
    *,
    scope: SearchScope,
    options: AnswerOptions,
) -> list[RetrievedChunk]:
    """The passages to answer from: the best ones and the rate tables they point to."""
    best = [c for c in ranked if c.score >= options.min_score][: options.sources]
    return await add_rate_tables(session, best, ranked, scope=scope)


async def answer_question(
    session: AsyncSession,
    question: str,
    models: Models,
    *,
    today: date,
    options: AnswerOptions,
    facts: SalaryFacts | None = None,
) -> GroundedAnswer:
    """Answer from the law in force for the year asked about, or refuse.

    Args:
        session: Session scoped to the asking tenant; row-level security decides what it sees.
        question: The user's question. Identifiers are masked before any model reads it.
        models: Loaded models.
        today: Local date in Pakistan, for the current tax year.
        options: Candidate and source limits.
        facts: Salary facts from an earlier round of the same question, with the user's reply.

    Returns:
        Supported claims with citations, a question for a missing fact, or a refusal.

    Raises:
        UpstreamUnavailableError: The language model failed; never answered without it.
    """
    question = mask_identifiers(question)
    year = choose_tax_year(question, today=today)
    salary, reading = await _salary_answer(session, question, models.llm, year=year, facts=facts)
    if salary:
        return salary
    with step("rewrite"):
        search, cost = await rewrite_question(models.llm, question)
    cost += reading
    sources, refusal = await find_sources(session, search, models, year=year, options=options)
    if refusal:
        return refuse(question, year, refusal)
    answer = await answer_from_sources(models.llm, question, sources, year=year, search=search)
    return replace(answer, usage=answer.usage + cost)


async def _salary_answer(
    session: AsyncSession,
    question: str,
    llm: LLM,
    *,
    year: TaxYearChoice,
    facts: SalaryFacts | None,
) -> tuple[GroundedAnswer | None, Usage]:
    """The next question or the figure, if this is about the asker's own salary."""
    usage = Usage()
    if len(year.mentioned) > 1:
        return None, usage  # a comparison of years
    if facts is None:
        with step("read_facts"):
            facts, usage = await read_facts(llm, question)
    if facts is None or not can_work_out(facts):
        return None, usage
    law = await find_salary_law(session, year.year)
    if law is None:
        return None, usage
    language = detect_language(question)
    outcome = decide(facts, law, language=language, year=str(year.year))
    if isinstance(outcome, FactNeeded):
        log.info("fact_asked_for", fact=outcome.fact.value)
        waiting = _finish(question, year, [], refusal=None, usage=usage)
        return replace(waiting, needs=outcome), usage
    sources = sources_of(facts, law)
    return _finish(question, year, sources, outcome, refusal=None, usage=usage), usage


async def answer_from_sources(
    llm: LLM,
    question: str,
    sources: list[RetrievedChunk],
    *,
    year: TaxYearChoice,
    search: SearchText,
) -> GroundedAnswer:
    """Write and check an answer from passages already found, with one second chance.

    Args:
        llm: The language model.
        question: The question, with identifiers already masked.
        sources: Passages in force for the year, best first.
        year: The tax year the passages were searched for.
        search: What was searched for; its English version helps the checker to see whether a
            passage is about the same thing.

    Returns:
        Supported claims with citations, or a refusal.
    """
    first = await _attempt(llm, question, sources, year=year, search=search)
    if first.refusal is not RefusalReason.NOT_SUPPORTED:
        return first
    # The checker quotes the law when it rejects a claim, often with the right figure in it.
    second = await _attempt(
        llm, question, sources, year=year, search=search, rejected=first.removed
    )
    return replace(second, usage=first.usage + second.usage)


async def _attempt(
    llm: LLM,
    question: str,
    sources: list[RetrievedChunk],
    *,
    year: TaxYearChoice,
    search: SearchText,
    rejected: Sequence[CheckedClaim] = (),
) -> GroundedAnswer:
    """One draft and its check. A draft that never became valid is a refusal, not a crash."""
    try:
        with step("write", second_try=bool(rejected)):
            draft, usage = await generate_answer(
                llm,
                question,
                sources,
                language=detect_language(question),
                tax_year=year.year,
                rejected=rejected,
            )
    except UnusableReplyError:
        log.warning("no_usable_draft", second_try=bool(rejected))
        return _finish(question, year, sources, refusal=RefusalReason.NOT_IN_SOURCES)
    if draft.insufficient_evidence or not draft.claims:
        return _finish(
            question,
            year,
            sources,
            refusal=RefusalReason.NOT_IN_SOURCES,
            ask=draft.clarifying_question,
            usage=usage,
        )
    with step("check", claims=len(draft.claims)) as checking:
        checked, cost = await verify_claims(
            llm, draft.claims, sources, search=search, tax_year=year.year
        )
        checking.note(verdicts=[c.verdict.value for c in checked])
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
    shown = [c for c in checked if refusal is None and c.verdict in STANDING]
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
