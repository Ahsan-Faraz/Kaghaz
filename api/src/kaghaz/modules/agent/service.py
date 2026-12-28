"""Business logic for agent runs: start, approve, continue, show.

A run belongs to the user who started it. Its tools follow the role that user has now, not the one
they had when it started.
"""

import asyncio
import re
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Literal
from uuid import UUID
from zoneinfo import ZoneInfo

import structlog
from langchain_core.runnables import RunnableConfig
from langgraph.types import Command
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.agent.graph import Agent, Limits, Toolbox, build_agent, first_state
from kaghaz.agent.law_tools import NO_DOCUMENT, LawTools
from kaghaz.agent.saver import OpenSession, TenantSaver
from kaghaz.agent.state import AgentState, ToolCallRecord, load_sources
from kaghaz.core.config import Settings
from kaghaz.core.enums import AgentStatus, AuditAction, ToolOutcome
from kaghaz.core.errors import ConflictError, ForbiddenError, NotFoundError
from kaghaz.core.pagination import Page
from kaghaz.core.principal import Principal
from kaghaz.core.trace import Sink, record, step
from kaghaz.core.types import TaxYear
from kaghaz.db.models import AgentRun, ToolCall
from kaghaz.modules.agent import repository
from kaghaz.modules.agent.notice_tools import TenantNotice
from kaghaz.modules.agent.schemas import (
    ApprovalCreate,
    RunAnswerRead,
    RunCreate,
    RunRead,
    RunSourceRead,
    RunSummary,
    StepRead,
    StoredResult,
)
from kaghaz.modules.audit.service import record as audit
from kaghaz.modules.chat.schemas import AmendmentRead, ClaimRead, LineBoxRead, RulingRead
from kaghaz.modules.notices import service as notices
from kaghaz.privacy.pii import mask_identifiers
from kaghaz.rag.language import detect_language
from kaghaz.rag.pipeline import AnswerOptions, Models
from kaghaz.rag.rulings import ruling_notes
from kaghaz.rag.schemas import CheckedClaim, GroundedAnswer, RefusalReason, RetrievedChunk, Verdict
from kaghaz.rag.timefilter import amendment_notes, choose_tax_year, find_tax_years
from kaghaz.security.permissions import Permission, ensure_permission, tool_rule
from kaghaz.security.ratelimit import AGENT_PER_USER, RateLimiter

log = structlog.get_logger(__name__)
_PAKISTAN = ZoneInfo("Asia/Karachi")
_STUCK = timedelta(minutes=15)  # longer than a run takes: its server died
_RECURSION = 60  # LangGraph's own guard; our step limit always comes first
_PLACEHOLDER = re.compile(r"\[([A-Z]+_\d+)\]")
_AUDITED = {
    ToolOutcome.DONE: AuditAction.AGENT_TOOL_USED,
    ToolOutcome.FAILED: AuditAction.AGENT_TOOL_USED,
    ToolOutcome.REFUSED: AuditAction.AGENT_TOOL_REFUSED,
    ToolOutcome.DECLINED: AuditAction.AGENT_TOOL_DECLINED,
}
type OnStep = Callable[[StepRead], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class Office:
    """What it takes to run the agent for one user."""

    open_session: OpenSession
    principal: Principal
    models: Models
    turn: asyncio.Semaphore  # shared with chat: one model job at a time
    settings: Settings
    trace_sink: Sink | None


async def start(
    session: AsyncSession, principal: Principal, asked: RunCreate, *, limiter: RateLimiter
) -> UUID:
    """Store a new run. Nothing runs yet.

    Raises:
        NotFoundError: There is no such notice in this tenant.
        ConflictError: The notice has not been read yet.
        ForbiddenError: This role may not read notices.
    """
    await limiter.hit("agent", str(principal.user_id), AGENT_PER_USER)
    if asked.notice_id:
        ensure_permission(principal, Permission.NOTICES_READ)
        await notices.get_masked(session, asked.notice_id)
    # A notice has its own [CNIC_1]; the user's must not turn into it.
    question = _PLACEHOLDER.sub(r"[YOUR_\1]", mask_identifiers(asked.question))
    run = AgentRun(
        id=uuid.uuid7(),
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        notice_id=asked.notice_id,
        question=question,
        status=AgentStatus.RUNNING.value,
    )
    session.add(run)
    _audit(session, principal, AuditAction.AGENT_STARTED, run.id)
    await session.commit()
    return run.id


async def settle_approval(
    session: AsyncSession,
    principal: Principal,
    run_id: UUID,
    decision: ApprovalCreate,
    *,
    limiter: RateLimiter,
) -> None:
    """Record the user's decision and take the run out of waiting.

    Raises:
        NotFoundError: This user has no such run.
        ConflictError: The run is not waiting for this tool (any more).
        ForbiddenError: The user's role may not use the tool.
    """
    await limiter.hit("agent", str(principal.user_id), AGENT_PER_USER)
    await _get(session, principal, run_id)
    if decision.approved and tool_rule(principal.role, decision.tool) is None:
        raise ForbiddenError
    if not await repository.claim_waiting(
        session, run_id, user_id=principal.user_id, tool=decision.tool.value
    ):
        raise ConflictError("This run is not waiting for that step.")
    if decision.approved:  # a refusal is recorded with the tool call
        _audit(session, principal, AuditAction.AGENT_TOOL_APPROVED, run_id)
    await session.commit()


async def take_interrupted(
    session: AsyncSession, principal: Principal, run_id: UUID, *, limiter: RateLimiter
) -> None:
    """Take over a run that stopped halfway, to continue it.

    Raises:
        NotFoundError: This user has no such run.
        ConflictError: The run is finished, waiting or still running.
    """
    await limiter.hit("agent", str(principal.user_id), AGENT_PER_USER)
    await _get(session, principal, run_id)
    if not await repository.claim_interrupted(
        session, run_id, user_id=principal.user_id, stuck=_STUCK
    ):
        raise ConflictError("This run was not interrupted.")
    await session.commit()


async def work(
    office: Office, run_id: UUID, *, on_step: OnStep, approved: bool | None = None
) -> RunRead:
    """Run the agent until it is done or waits for the user.

    Args:
        office: Models, limits and the user.
        run_id: A run that ``start``, ``settle_approval`` or ``take_interrupted`` handed out.
        on_step: Called after every tool call.
        approved: The user's decision, when the run was waiting for one.

    Returns:
        The run as the user sees it.
    """
    principal = office.principal
    async with office.open_session() as session:
        run = await _get(session, principal, run_id)
        question, notice_id = run.question, run.notice_id
        details = await _details(session, office.settings, notice_id)
        await session.rollback()
        saver = TenantSaver(office.open_session, principal.tenant_id)
        agent = build_agent(
            _toolbox(office, session, run_id, notice_id, on_step=on_step, details=details), saver
        )
        try:
            with record("agent", run_id, sink=office.trace_sink) as trace:
                trace.note(tenant_id=str(principal.tenant_id), user_id=str(principal.user_id))
                with step("wait"):
                    await office.turn.acquire()
                try:
                    state, waiting = await _drive(agent, saver, run_id, question, approved)
                finally:
                    office.turn.release()
                trace.keep(input=question, output=_plain(state))
                trace.note(steps=state["steps"], stopped=state["stopped"], waiting=waiting)
        except BaseException:  # reason: also when the user leaves; the run can be continued
            await _set(office, run_id, AgentStatus.INTERRUPTED)
            raise
        if waiting:
            await _set(office, run_id, AgentStatus.WAITING, waiting_for=waiting)
        else:
            await _set(office, run_id, AgentStatus.DONE, result=_result(state))
            await saver.adelete_thread(str(run_id))
    async with office.open_session() as session:
        return await get_run(session, principal, office.settings, run_id)


async def list_runs(
    session: AsyncSession, principal: Principal, *, limit: int, cursor: UUID | None
) -> Page[RunSummary]:
    """The user's own runs, newest first."""
    rows = await repository.list_page(
        session, user_id=principal.user_id, limit=limit + 1, before=cursor
    )
    items = [RunSummary.model_validate(row) for row in rows[:limit]]
    return Page[RunSummary](items=items, next_cursor=items[-1].id if len(rows) > limit else None)


async def get_run(
    session: AsyncSession, principal: Principal, settings: Settings, run_id: UUID
) -> RunRead:
    """A run with the original personal details, for the user who started it."""
    run = await _get(session, principal, run_id)
    details = await _details(session, settings, run.notice_id)
    calls = await repository.tool_calls(session, run_id)
    drafted = any(c.tool == "draft_reply" and c.outcome == "done" for c in calls)
    result = StoredResult.model_validate(run.result) if run.result else None
    return RunRead(
        id=run.id,
        question=run.question,
        notice_id=run.notice_id,
        status=AgentStatus(run.status),
        waiting_for=run.waiting_for,  # type: ignore[arg-type]  # reason: validated by Pydantic
        steps=[
            _step(c.step_no, c.tool, c.args, c.outcome, c.result_summary, details=details)
            for c in calls
        ],
        answer=await _present(session, run, result, details) if result else None,
        draft_reply=await notices.read_draft(session, settings, run.notice_id)
        if drafted and run.notice_id
        else None,
        stopped=result.stopped if result else None,
        cost_usd=result.cost_usd if result else None,
        created_at=run.created_at,
    )


def _toolbox(
    office: Office,
    session: AsyncSession,
    run_id: UUID,
    notice_id: UUID | None,
    *,
    on_step: OnStep,
    details: dict[str, str],
) -> Toolbox:
    settings, principal = office.settings, office.principal

    async def settled(call: ToolCallRecord, approved: bool | None) -> None:
        await _save_call(office, run_id, call, approved=approved)
        await on_step(
            _step(
                call["step"],
                call["tool"],
                call["args"],
                call["outcome"],
                call["summary"],
                details=details,
            )
        )

    return Toolbox(
        role=principal.role,
        llm=office.models.llm,
        law=LawTools(session, office.models, AnswerOptions.from_settings(settings), today=_today()),
        notice=TenantNotice(office.open_session, principal, settings, notice_id)
        if notice_id
        else None,
        limits=Limits(settings.agent_max_steps, settings.agent_max_cost_usd),
        on_settled=settled,
    )


async def _drive(
    agent: Agent, saver: TenantSaver, run_id: UUID, question: str, approved: bool | None
) -> tuple[AgentState, str | None]:
    """Run until the end or a question to the user; returns the state and the waiting tool."""
    config: RunnableConfig = {
        "configurable": {"thread_id": str(run_id)},
        "recursion_limit": _RECURSION,
    }
    given: Any  # reason: LangGraph takes a state, a command, or None to continue
    if approved is not None:
        given = Command(resume=approved)
    elif await saver.aget_tuple(config):
        given = None
    else:
        given = _first(question)
    await agent.ainvoke(given, config, durability="sync")
    snapshot = await agent.aget_state(config)
    state: Any = snapshot.values  # reason: LangGraph returns a plain dict
    waiting = snapshot.interrupts[0].value["tool"] if snapshot.interrupts else None
    return state, waiting


def _first(question: str) -> AgentState:
    year = choose_tax_year(question, today=_today())
    mentioned = [y.value for y in find_tax_years(question, today=_today())]
    return first_state(
        question,
        language=detect_language(question),
        tax_year=year.year.value,
        assumed=year.assumed,
        years=mentioned,
    )


async def _save_call(
    office: Office, run_id: UUID, call: ToolCallRecord, *, approved: bool | None
) -> None:
    """Record a tool call and its audit entry together."""
    principal, outcome = office.principal, ToolOutcome(call["outcome"])
    async with office.open_session() as session:
        session.add(
            ToolCall(
                id=uuid.uuid7(),
                tenant_id=principal.tenant_id,
                run_id=run_id,
                step_no=call["step"],
                tool=call["tool"],
                args=call["args"],
                allowed=outcome in {ToolOutcome.DONE, ToolOutcome.FAILED},
                approved_by=principal.user_id if approved else None,
                outcome=outcome.value,
                result_summary=call["summary"],
            )
        )
        _audit(session, principal, _AUDITED[outcome], run_id, tool=call["tool"])
        await session.commit()


async def _set(
    office: Office,
    run_id: UUID,
    status: AgentStatus,
    *,
    waiting_for: str | None = None,
    result: StoredResult | None = None,
) -> None:
    async with office.open_session() as session:
        run = await _get(session, office.principal, run_id)
        run.status, run.waiting_for = status.value, waiting_for
        run.result = result.model_dump(mode="json") if result else None
        await session.commit()


def _result(state: AgentState) -> StoredResult:
    answer = state["answer"]
    if answer is None:  # the cost limit ended the run before anything was written
        answer = {
            "claims": [],
            "refusal": RefusalReason.NOTHING_RELEVANT.value,
            "clarifying_question": None,
        }
    return StoredResult.model_validate(
        {key: state[key] for key in _KEPT}  # type: ignore[literal-required]
        | {key: answer[key] for key in ("claims", "refusal", "clarifying_question")}
        | {"sources": state["retrieved"], "finished_on": _today()}
    )


_KEPT = (
    "language",
    "tax_year",
    "tax_year_assumed",
    "stopped",
    "steps",
    "tokens_in",
    "tokens_out",
    "cost_usd",
)


async def _present(
    session: AsyncSession, run: AgentRun, result: StoredResult, details: dict[str, str]
) -> RunAnswerRead:
    sources = load_sources(result.sources)
    claims = [
        CheckedClaim(
            text=c["text"],
            citations=tuple(c["citations"]),
            verdict=Verdict(c["verdict"]),
            reason=c["reason"],
            condition=c["condition"],
        )
        for c in result.claims
    ]
    cited = sorted({n for claim in claims for n in claim.citations})
    law = [s for n in cited for s in [sources[n - 1]] if source_kind(s, run) == "law"]
    answer = GroundedAnswer(
        question=run.question,
        language=result.language,
        tax_year=TaxYear(result.tax_year),
        tax_year_assumed=result.tax_year_assumed,
        sources=tuple(sources),
        claims=tuple(claims),
        removed=(),
        refusal=result.refusal,
    )
    return RunAnswerRead(
        language=result.language,
        tax_year=result.tax_year,
        tax_year_assumed=result.tax_year_assumed,
        claims=[
            ClaimRead(
                text=notices.unmasked(c.text, details),
                citations=list(c.citations),
                support="supported" if c.verdict is Verdict.SUPPORTED else "partial",
                condition=notices.unmasked(c.condition, details),
            )
            for c in claims
        ],
        sources=[_source(n, sources[n - 1], run, details) for n in cited],
        later_amendments=[
            AmendmentRead(act_title=n.act_title, from_tax_year=n.from_tax_year.value)
            for n in await amendment_notes(session, law)
        ],
        court_rulings=[
            RulingRead.model_validate(r) for r in await ruling_notes(session, answer, law)
        ],
        refusal=result.refusal,
        clarifying_question=notices.unmasked(result.clarifying_question, details),
    )


def source_kind(source: RetrievedChunk, run: AgentRun) -> Literal["law", "notice", "worked_out"]:
    """Where a source of a run comes from."""
    if source.document_id == NO_DOCUMENT:
        return "worked_out"
    return "notice" if source.chunk_id == run.notice_id else "law"


def _source(
    number: int, source: RetrievedChunk, run: AgentRun, details: dict[str, str]
) -> RunSourceRead:
    kind = source_kind(source, run)
    real = kind != "worked_out"
    return RunSourceRead.model_validate(
        {
            "number": number,
            "kind": kind,
            "document_id": source.document_id if real else None,
            "title": source.document_title,
            "hierarchy": source.hierarchy,
            "text": notices.unmasked(source.text, details) if kind == "notice" else source.text,
            "page": source.page_start if real else None,
            "line_boxes": [LineBoxRead.model_validate(b) for b in source.line_boxes],
        }
    )


def _step(  # reason: the columns of one record
    number: int,
    tool: str,
    args: dict[str, Any],
    outcome: str,
    summary: str,
    *,
    details: dict[str, str],
) -> StepRead:
    return StepRead.model_validate(
        {
            "number": number,
            "tool": tool,
            "arguments": notices.unmasked(args, details),
            "outcome": outcome,
            "summary": notices.unmasked(summary, details),
        }
    )


async def _details(
    session: AsyncSession, settings: Settings, notice_id: UUID | None
) -> dict[str, str]:
    return await notices.personal_details(session, settings, notice_id) if notice_id else {}


async def _get(session: AsyncSession, principal: Principal, run_id: UUID) -> AgentRun:
    run = await repository.get(session, run_id, user_id=principal.user_id)
    if run is None:  # absent or someone else's: indistinguishable on purpose
        raise NotFoundError
    return run


def _plain(state: AgentState) -> str:
    """The masked answer, for the trace."""
    return "\n".join(c["text"] for c in (state["answer"] or {}).get("claims", []))


def _today() -> date:
    return datetime.now(_PAKISTAN).date()


def _audit(
    session: AsyncSession,
    principal: Principal,
    action: AuditAction,
    run_id: UUID,
    *,
    tool: str | None = None,
) -> None:
    audit(
        session,
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        action=action,
        target=f"agent_run:{run_id}" + (f":{tool}" if tool else ""),
    )
