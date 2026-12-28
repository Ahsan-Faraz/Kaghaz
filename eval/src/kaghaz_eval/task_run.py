"""Run a confirmed mistake of the agent again, and score it like any other answer."""

import re
from dataclasses import replace

from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.agent.graph import Limits, Toolbox
from kaghaz.agent.law_tools import NO_DOCUMENT, LawTools
from kaghaz.agent.state import AgentState, ToolCallRecord, load_sources, years_asked
from kaghaz.core.enums import Role, ToolOutcome
from kaghaz.core.types import TaxYear
from kaghaz.privacy.pii import mask_identifiers
from kaghaz.rag.pipeline import AnswerOptions, Models
from kaghaz.rag.schemas import (
    CheckedClaim,
    GroundedAnswer,
    RefusalReason,
    RetrievedChunk,
    SearchText,
    Verdict,
)
from kaghaz_eval.agent_run import TODAY, run_to_end
from kaghaz_eval.answer_run import AnswerResult
from kaghaz_eval.metrics.generation import score_answer
from kaghaz_eval.schemas import GoldenCase


async def answer_task(
    session: AsyncSession,
    case: GoldenCase,
    models: Models,
    *,
    options: AnswerOptions,
    limits: Limits,
) -> AnswerResult:
    """Give the case to the agent, without a notice: those never become test cases."""

    async def settled(_call: ToolCallRecord, _approved: bool | None) -> None:
        """Nothing is stored in an evaluation."""

    law = LawTools(session, models, options, today=TODAY)
    box = Toolbox(Role.VIEWER, models.llm, law, None, limits, settled)
    state, _ = await run_to_end(box, mask_identifiers(case.question), approve=False)
    return score_task(case, state)


def score_task(case: GoldenCase, state: AgentState) -> AnswerResult:
    """Score the end of a run. Comparing the right section counts as citing it."""
    done = [c["args"] for c in state["tool_calls"] if c["outcome"] == ToolOutcome.DONE.value]
    answer = _as_answer(state)
    score = score_answer(case, answer)
    compared = {n for n, s in enumerate(answer.sources, start=1) if _compares(case, s)}
    if compared and not case.should_refuse:
        cited = any(compared & set(claim.citations) for claim in answer.claims)
        score = replace(
            score,
            evidence_found=True,
            cites_expected=None if answer.refusal else bool(score.cites_expected) or cited,
        )
    return AnswerResult(
        case, SearchText(case.question), answer, score, frozenset(years_asked(done))
    )


def _compares(case: GoldenCase, source: RetrievedChunk) -> bool:
    """Whether this is the comparison of an expected section, made by code from its full text."""
    if source.document_id != NO_DOCUMENT:
        return False
    for passage in case.expected_passages:
        law = re.escape(passage.law.partition(",")[0])  # a comparison leaves out the year
        section = re.escape(passage.section or "-")
        if re.search(rf"section {section}(\(\w+\))? of the {law}\b", source.text):
            return True
    return False


def _as_answer(state: AgentState) -> GroundedAnswer:
    written = state["answer"]
    claims = [
        CheckedClaim(
            text=c["text"],
            citations=tuple(c["citations"]),
            verdict=Verdict(c["verdict"]),
            reason=c["reason"],
            condition=c["condition"],
        )
        for c in (written or {}).get("claims", [])
    ]
    refusal = written["refusal"] if written else RefusalReason.NOTHING_RELEVANT.value
    return GroundedAnswer(
        question=state["question"],
        language=state["language"],  # type: ignore[arg-type]  # reason: one of ours, kept as text
        tax_year=TaxYear(state["tax_year"]),
        tax_year_assumed=state["tax_year_assumed"],
        sources=tuple(load_sources(state["retrieved"])),
        claims=tuple(claims),
        removed=(),
        refusal=RefusalReason(refusal) if refusal else None,
    )
