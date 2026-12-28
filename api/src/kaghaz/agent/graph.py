"""The agent: understand -> decide -> (approve) -> act -> decide ... -> write -> check.

Searching, reranking and the tax-year filter happen inside the ``search_law`` tool, so a question
about a notice does not pay for a search it does not need.

What keeps it safe is code, not the prompt: the role decides which tools exist, some wait for a
person, the number of steps and the cost are capped, and only checked claims are shown.
"""

import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, replace
from typing import Any, Literal

import structlog
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt

from kaghaz.agent.grounding import states_date, states_number
from kaghaz.agent.law_tools import NO_DOCUMENT, LawTools
from kaghaz.agent.state import AgentState, ToolCallRecord, dump_sources, load_sources
from kaghaz.agent.tools import (
    CHOSEN,
    NOTICE_TOOLS,
    Action,
    CalculateDeadline,
    CompareVersions,
    Decision,
    DraftReply,
    ExtractNotice,
    Finish,
    GetSection,
    NoticeTools,
    SearchLaw,
    ToolResult,
    describe,
)
from kaghaz.agent.unchanged import Unchanged, say_unchanged
from kaghaz.core.enums import Role, ToolOutcome
from kaghaz.core.trace import step
from kaghaz.core.types import TaxYear
from kaghaz.llm.adapter import LLM, Usage
from kaghaz.llm.pricing import api_equivalent_usd
from kaghaz.prompts import load_prompt
from kaghaz.rag.generate import as_data, render_sources
from kaghaz.rag.refuse import clarifying_question
from kaghaz.rag.rewrite import rewrite_question
from kaghaz.rag.schemas import (
    CheckedClaim,
    DraftAnswer,
    DraftClaim,
    RefusalReason,
    RetrievedChunk,
    SearchText,
    Verdict,
)
from kaghaz.rag.verify import STANDING, enough_support, verify_claims
from kaghaz.security.permissions import Tool, tool_rule

log = structlog.get_logger(__name__)
DECIDE_VERSION = 1
ANSWER_VERSION = 1
MAX_SOURCES = 8
_SOURCE_CHARS = 16_000  # with the prompt and the reply this fits the 8,192-token context
_SUMMARY_CHARS = 1_200
_MAX_TRIES = 2
_YEAR = re.compile(r"\b20\d\d\b")
type Agent = CompiledStateGraph[AgentState, None, AgentState, AgentState]
type OnSettled = Callable[[ToolCallRecord, bool | None], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class Limits:
    """Hard limits of one run."""

    max_steps: int
    max_cost_usd: float


@dataclass(frozen=True, slots=True)
class Toolbox:
    """Everything a run may touch."""

    role: Role
    llm: LLM
    law: LawTools
    notice: NoticeTools | None  # None: no notice was attached
    limits: Limits
    on_settled: OnSettled  # writes the record of a tool call before the run goes on

    def offered(self) -> list[Tool]:
        """Tools this role may use on this run."""
        return [
            tool
            for tool in Tool
            if tool_rule(self.role, tool) and (self.notice or tool not in NOTICE_TOOLS)
        ]


def build_agent(box: Toolbox, saver: BaseCheckpointSaver[Any]) -> Agent:
    """Wire the graph for one request."""
    nodes = _Nodes(box)
    graph = StateGraph(AgentState)
    graph.add_node("understand", nodes.understand)
    graph.add_node("decide", nodes.decide)
    graph.add_node("approve", nodes.approve)
    graph.add_node("act", nodes.act)
    graph.add_node("write", nodes.write)
    graph.add_node("check", nodes.check)
    graph.add_edge(START, "understand")
    graph.add_edge("understand", "decide")
    graph.add_conditional_edges("decide", nodes.after_decide)
    graph.add_edge("approve", "act")
    graph.add_conditional_edges("act", nodes.after_act)
    graph.add_conditional_edges("write", nodes.after_write)
    graph.add_conditional_edges("check", nodes.after_check)
    return graph.compile(checkpointer=saver)


def first_state(
    question: str, *, language: str, tax_year: int, assumed: bool, years: list[int]
) -> AgentState:
    """The state a run starts from. ``question`` must already be masked."""
    return AgentState(
        question=question,
        english=None,
        language=language,
        tax_year=tax_year,
        tax_year_assumed=assumed,
        years=years,
        retrieved=[],
        unchanged=[],
        action=None,
        tool_calls=[],
        steps=0,
        needs_approval=False,
        approved=None,
        draft=None,
        answer=None,
        tries=0,
        tokens_in=0,
        tokens_out=0,
        cost_usd=0.0,
        stopped=None,
    )


class _Nodes:
    def __init__(self, box: Toolbox) -> None:
        self._box = box

    async def understand(self, state: AgentState) -> dict[str, Any]:
        """Translate the question once, for planning and for the checker."""
        search, usage = await rewrite_question(self._box.llm, state["question"])
        return {"english": search.english} | _spent(state, usage)

    async def decide(self, state: AgentState) -> dict[str, Any]:
        """Let the model choose the next step, unless a limit has been reached."""
        limits = self._box.limits
        if state["steps"] >= limits.max_steps:
            return {"action": None, "stopped": "steps"}
        if state["cost_usd"] >= limits.max_cost_usd:
            return {"action": None, "stopped": "cost"}
        decision, usage = await self._choose(state)
        if _repeats(state, decision):
            decision, more = await self._choose(state, already_done=decision.action.tool)
            usage += more
        spent = _spent(state, usage)
        chosen: Action | Finish = decision.action
        if chosen.tool == "finish" or _repeats(state, decision):
            if not (decision.reply_wanted and self._reply_open(state)):
                return {"action": None} | spent
            chosen = DraftReply(tool="draft_reply")  # forgotten: the user is asked first anyway
        action = chosen.model_dump(mode="json")
        rule = tool_rule(self._box.role, Tool(chosen.tool))
        return {
            "action": action,
            "needs_approval": bool(rule and rule.needs_approval),
            "approved": None,
        } | spent

    async def _choose(
        self, state: AgentState, *, already_done: str | None = None
    ) -> tuple[Decision, Usage]:
        prompt = load_prompt("agent_decide", DECIDE_VERSION)
        user = self._situation(state)
        if already_done:
            user += f"\n\nYou chose `{already_done}` again with the same arguments. Choose another."
        with step("decide", number=state["steps"] + 1) as deciding:
            decision, usage = await self._box.llm.structured(
                Decision,
                prompt_id=prompt.prompt_id,
                system=prompt.text,
                user=user,
                max_tokens=250,
            )
            deciding.note(tool=decision.action.tool)
        return decision, usage

    def _reply_open(self, state: AgentState) -> bool:
        """Whether a draft is possible and has not been settled yet."""
        settled = any(call["tool"] == Tool.DRAFT_REPLY.value for call in state["tool_calls"])
        return Tool.DRAFT_REPLY in self._box.offered() and not settled

    def after_decide(self, state: AgentState) -> Literal["approve", "act", "write", "__end__"]:
        """Where a decision leads."""
        if state["stopped"] == "cost":
            return "__end__"
        if state["action"] is None:
            return "write"
        return "approve" if state["needs_approval"] else "act"

    async def approve(self, state: AgentState) -> dict[str, Any]:
        """Wait for a person. The run is saved and stops here until they decide."""
        action = state["action"] or {}
        return {"approved": interrupt({"tool": action["tool"]}) is True}

    async def act(self, state: AgentState) -> dict[str, Any]:
        """Run the chosen tool if this role may, and record what happened either way."""
        chosen = CHOSEN.validate_python(state["action"])
        tool = Tool(chosen.tool)
        with step("tool", tool=tool.value) as running:
            outcome, result = await self._settle(state, tool, chosen)
            running.note(outcome=outcome.value)
        call = ToolCallRecord(
            step=state["steps"] + 1,
            tool=tool.value,
            args=chosen.model_dump(mode="json", exclude={"tool"}),
            outcome=outcome.value,
            summary=result.summary[:_SUMMARY_CHARS],
        )
        await self._box.on_settled(call, state["approved"])
        assumed = state["tax_year_assumed"] and result.years
        return {
            "tax_year": result.years[0] if assumed else state["tax_year"],
            "tool_calls": [*state["tool_calls"], call],
            "steps": state["steps"] + 1,
            "retrieved": _merge(state["retrieved"], result.sources),
            "unchanged": [*_unchanged(state), *([result.unchanged] if result.unchanged else [])],
            "years": sorted({*state["years"], *result.years}),
            "action": None,
            "needs_approval": False,
        }

    async def _settle(
        self, state: AgentState, tool: Tool, chosen: Action | Finish
    ) -> tuple[ToolOutcome, ToolResult]:
        rule = tool_rule(self._box.role, tool)
        if rule is None:
            return ToolOutcome.REFUSED, ToolResult("Your role may not use this tool.")
        # Asked of the rule again, not of the saved state: a changed state must not open a tool.
        if rule.needs_approval and state["approved"] is not True:
            return ToolOutcome.DECLINED, ToolResult("The user did not approve this step.")
        result = await self._run(state, chosen)
        return (ToolOutcome.DONE if result.ok else ToolOutcome.FAILED), result

    async def _run(  # reason: one line per tool
        self, state: AgentState, chosen: Action | Finish
    ) -> ToolResult:
        law, notice = self._box.law, self._box.notice
        if isinstance(chosen, SearchLaw):
            return await law.search_law(chosen, year=_year(state, chosen.tax_year))
        if isinstance(chosen, GetSection):
            return await law.get_section(chosen, year=_year(state, chosen.tax_year))
        if isinstance(chosen, CompareVersions):
            return await self._compare(state, chosen)
        if isinstance(chosen, CalculateDeadline):
            return self._count(state, chosen)
        if notice is None:
            return ToolResult("No notice is attached to this question.", ok=False)
        reading = isinstance(chosen, ExtractNotice)
        return await (notice.extract_notice() if reading else notice.draft_reply())

    def _count(self, state: AgentState, chosen: CalculateDeadline) -> ToolResult:
        known = [state["question"], *(source["text"] for source in state["retrieved"])]
        if not states_number(chosen.days, known):
            reason = f"{chosen.days} days is not in the question or in anything read so far."
            return ToolResult(f"{reason} Find the number of days in the law first.", ok=False)
        if not states_date(chosen.issue_date, known):
            return ToolResult("That starting date is not in the question or the notice.", ok=False)
        return self._box.law.deadline(chosen)

    async def _compare(self, state: AgentState, chosen: CompareVersions) -> ToolResult:
        known = {*state["years"], state["tax_year"]}
        if not {chosen.year_a, chosen.year_b} <= known:
            years = ", ".join(map(str, sorted(known)))
            return ToolResult(f"Compare only years from the question: {years}.", ok=False)
        return await self._box.law.compare_versions(chosen)

    def after_act(self, state: AgentState) -> Literal["decide"]:
        """Every tool leads back to a decision; the limits are checked there."""
        return "decide"

    async def write(self, state: AgentState) -> dict[str, Any]:
        """Draft the answer from what the tools found."""
        sources = load_sources(state["retrieved"])
        if not sources:
            return {"answer": _refusal(state, RefusalReason.NOTHING_RELEVANT)}
        same = _same_text(state)
        if same and len(same["claims"]) == len(sources):  # nothing else was found
            return {"answer": same}
        prompt = load_prompt("agent_answer", ANSWER_VERSION)
        rejected = (state["answer"] or {}).get("removed", [])
        user = (
            f"{render_sources(sources, range(1, len(sources) + 1))}\n\n"
            f"Edition of the law: tax year {state['tax_year']}\n"
            f"<question>{as_data(state['question'])}</question>"
        )
        if rejected:
            user += "\n\nRejected claims:\n" + "\n".join(
                f"<rejected>{as_data(c['text'])}</rejected>\n<checked>{as_data(c['reason'])}</checked>"
                for c in rejected
            )
        user += f"\n\nAnswer language: {state['language']}"
        with step("write", second_try=bool(rejected)):
            draft, usage = await self._box.llm.structured(
                DraftAnswer,
                prompt_id=prompt.prompt_id,
                system=prompt.text,
                user=user,
                max_tokens=900,
            )
        spent = _spent(state, usage)
        if draft.insufficient_evidence or not draft.claims:
            ask = draft.clarifying_question
            refusal = _refusal(state, RefusalReason.NOT_IN_SOURCES, ask=ask)
            return {"answer": same or refusal} | spent
        return {"draft": draft.model_dump(mode="json"), "answer": None} | spent

    def after_write(self, state: AgentState) -> Literal["check", "__end__"]:
        """A refusal needs no check."""
        return "__end__" if state["answer"] else "check"

    async def check(self, state: AgentState) -> dict[str, Any]:
        """Keep only claims that their sources prove."""
        claims = [DraftClaim.model_validate(c) for c in (state["draft"] or {})["claims"]]
        with step("check", claims=len(claims)) as checking:
            checked, usage = await verify_claims(
                self._box.llm,
                claims,
                load_sources(state["retrieved"]),
                search=SearchText(state["question"], state["english"]),
                tax_year=TaxYear(state["tax_year"]),
            )
            checking.note(verdicts=[c.verdict.value for c in checked])
        sources = load_sources(state["retrieved"])
        answer = _answer(state, [_with_printed_years(c, sources) for c in checked])
        tries = state["tries"] + 1
        if answer["refusal"] and tries >= _MAX_TRIES and (same := _same_text(state)):
            answer = same | {"removed": answer["removed"]}
        return {"answer": answer, "tries": tries} | _spent(state, usage)

    def after_check(self, state: AgentState) -> Literal["write", "__end__"]:
        """One second chance after a failed check, if the budget allows."""
        failed = (state["answer"] or {})["refusal"] == RefusalReason.NOT_SUPPORTED.value
        again = state["tries"] < _MAX_TRIES and state["cost_usd"] < self._box.limits.max_cost_usd
        return "write" if failed and again else "__end__"

    def _situation(self, state: AgentState) -> str:
        done = [
            f'<step number="{c["step"]}" tool="{c["tool"]}" outcome="{c["outcome"]}" '
            f'arguments="{as_data(json.dumps(c["args"])).replace(chr(34), chr(39))}">\n'
            f"{as_data(c['summary'])}\n</step>"
            for c in state["tool_calls"]
        ]
        english = state["english"]
        parts = [
            f"Tools you may use:\n{describe(self._box.offered())}\n- `finish`: Stop and answer.",
            f"Notice attached: {'yes' if self._box.notice else 'no'}",
            f"Tax year: {state['tax_year']}"
            + (" (assumed, the question names none)" if state["tax_year_assumed"] else ""),
            f"Today: {self._box.law.today.isoformat()}",
            f"<question>{as_data(state['question'])}</question>",
            f"<question_in_english>{as_data(english)}</question_in_english>" if english else "",
            "Steps done:\n" + ("\n".join(done) or "none"),
            f"Steps left: {self._box.limits.max_steps - state['steps']}",
        ]
        return "\n\n".join(part for part in parts if part)


def _year(state: AgentState, wanted: int | None) -> TaxYear:
    """The year to search: only one the user or the notice named, else the year of the question."""
    return TaxYear(wanted if wanted in state["years"] else state["tax_year"])


def _repeats(state: AgentState, decision: Decision) -> bool:
    """Whether a step was done before and trying again cannot help.

    A step that failed may be tried again once another step has found something since.
    """
    action = decision.action.model_dump(mode="json")
    calls = state["tool_calls"]
    earlier = [n for n, c in enumerate(calls) if {"tool": c["tool"], **c["args"]} == action]
    if not earlier:
        return False
    last = earlier[-1]
    since = any(c["outcome"] == ToolOutcome.DONE.value for c in calls[last + 1 :])
    return not (calls[last]["outcome"] == ToolOutcome.FAILED.value and since)


def _spent(state: AgentState, usage: Usage) -> dict[str, Any]:
    tokens_in = state["tokens_in"] + usage.tokens_in
    tokens_out = state["tokens_out"] + usage.tokens_out
    return {
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "cost_usd": float(api_equivalent_usd(tokens_in, tokens_out)),
    }


def _merge(stored: list[dict[str, Any]], found: list[RetrievedChunk]) -> list[dict[str, Any]]:
    """Add new passages while they fit into the model's context.

    A result worked out by code is what the question asked for, so passages found earlier make
    room for it, the latest first. Numbers are given when the answer is written, after all steps.
    """
    merged = list(stored)
    for source in dump_sources(found):
        if any(source["chunk_id"] == known["chunk_id"] for known in merged):
            continue
        while not _fits(source, merged) and _worked_out(source):
            passages = [n for n, known in enumerate(merged) if not _worked_out(known)]
            if not passages:
                break
            del merged[passages[-1]]
        if _fits(source, merged):
            merged.append(source)
    return merged


def _fits(source: dict[str, Any], stored: list[dict[str, Any]]) -> bool:
    used = sum(len(known["text"]) for known in stored)
    return len(stored) < MAX_SOURCES and used + len(source["text"]) <= _SOURCE_CHARS


def _worked_out(source: dict[str, Any]) -> bool:
    return bool(source["document_id"] == str(NO_DOCUMENT))


def _with_printed_years(claim: CheckedClaim, sources: list[RetrievedChunk]) -> CheckedClaim:
    """Reject a year that the cited notice or calculation does not print.

    The shared checker accepts the year of the search, which is right for passages of law. A
    notice sent in tax year 2026 can be about 2024, and mixing them up would be a serious error.
    """
    cited = [sources[n - 1] for n in claim.citations]
    if any(source.hierarchy for source in cited):
        return claim
    printed = " ".join(source.text for source in cited)
    strange = [year for year in _YEAR.findall(claim.text) if year not in printed]
    if not strange:
        return claim
    return replace(
        claim, verdict=Verdict.UNSUPPORTED, reason=f"The source does not mention {strange[0]}."
    )


def _answer(state: AgentState, checked: list[CheckedClaim]) -> dict[str, Any]:
    if not enough_support(checked):
        failed = [_plain(c) for c in checked]
        return _refusal(state, RefusalReason.NOT_SUPPORTED) | {"removed": failed}
    return {
        "claims": [_plain(c) for c in checked if c.verdict in STANDING],
        "removed": [_plain(c) for c in checked if c.verdict not in STANDING],
        "refusal": None,
        "clarifying_question": None,
    }


def _unchanged(state: AgentState) -> list[Unchanged]:
    """Comparisons that found no difference. A run saved by an older version has no such list."""
    return state.get("unchanged", [])


def _same_text(state: AgentState) -> dict[str, Any] | None:
    """The answer that sections did not change: proven by code, so no model has to agree."""
    numbers = {source["chunk_id"]: n for n, source in enumerate(state["retrieved"], start=1)}
    language: Any = state["language"]  # reason: stored as text, always set by detect_language
    claims = [
        CheckedClaim(
            text=say_unchanged(found, language),
            citations=(numbers[found["chunk_id"]],),
            verdict=Verdict.SUPPORTED,
            reason="Code compared the two editions word by word.",
        )
        for found in _unchanged(state)
        if found["chunk_id"] in numbers
    ]
    if not claims:
        return None
    plain = [_plain(claim) for claim in claims]
    return {"claims": plain, "removed": [], "refusal": None, "clarifying_question": None}


def _refusal(state: AgentState, reason: RefusalReason, *, ask: str | None = None) -> dict[str, Any]:
    language: Any = state["language"]  # reason: stored as text, always set by detect_language
    year = TaxYear(state["tax_year"])
    return {
        "claims": [],
        "removed": [],
        "refusal": reason.value,
        "clarifying_question": clarifying_question(reason, language, year, suggested=ask),
    }


def _plain(claim: CheckedClaim) -> dict[str, Any]:
    verdict: Verdict = claim.verdict
    return asdict(claim) | {"verdict": verdict.value, "citations": list(claim.citations)}
