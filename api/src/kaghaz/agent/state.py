"""What the agent remembers between steps. Plain JSON values only: it is stored in Postgres."""

from collections.abc import Iterable
from typing import Any, TypedDict

from pydantic import TypeAdapter

from kaghaz.agent.unchanged import Unchanged
from kaghaz.rag.schemas import RetrievedChunk

_SOURCES = TypeAdapter(list[RetrievedChunk])


class ToolCallRecord(TypedDict):
    """One settled tool call. Text in it is masked."""

    step: int
    tool: str
    args: dict[str, Any]  # reason: each tool has its own arguments
    outcome: str
    summary: str


class AgentState(TypedDict):
    """State of one run (CLAUDE.md section 13)."""

    question: str  # identifiers masked
    english: str | None  # translation, when the question is not English
    language: str
    tax_year: int
    tax_year_assumed: bool
    years: list[int]  # the only years a tool may ask for
    retrieved: list[dict[str, Any]]  # numbered from 1 in the answer
    unchanged: list[Unchanged]  # comparisons that found no difference
    action: dict[str, Any] | None  # what the model wants to do next
    tool_calls: list[ToolCallRecord]
    steps: int
    needs_approval: bool
    approved: bool | None
    draft: dict[str, Any] | None  # an unchecked answer
    answer: dict[str, Any] | None
    tries: int
    tokens_in: int
    tokens_out: int
    cost_usd: float  # API-equivalent estimate: local models have no price, but the cap must work
    stopped: str | None  # why it ended early: "steps" or "cost"


def dump_sources(sources: list[RetrievedChunk]) -> list[dict[str, Any]]:
    """Passages as JSON values."""
    dumped: list[dict[str, Any]] = _SOURCES.dump_python(sources, mode="json")
    return dumped


def load_sources(stored: list[dict[str, Any]]) -> list[RetrievedChunk]:
    """The passages back from ``dump_sources``."""
    return _SOURCES.validate_python(stored)


def years_asked(arguments: Iterable[dict[str, Any]]) -> set[int]:
    """The tax years whose law was read, from the arguments of the tool calls."""
    names = ("tax_year", "year_a", "year_b")
    return {args[name] for args in arguments for name in names if isinstance(args.get(name), int)}
