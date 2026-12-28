"""Pydantic request and response models for agent runs."""

from datetime import date, datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

from kaghaz.core.enums import AgentStatus, ToolOutcome
from kaghaz.modules.chat.schemas import (
    DISCLAIMER,
    AmendmentRead,
    ClaimRead,
    LineBoxRead,
    RulingRead,
)
from kaghaz.modules.notices.schemas import DraftReply
from kaghaz.rag.language import Language
from kaghaz.rag.schemas import RefusalReason
from kaghaz.security.permissions import Tool


class RunCreate(BaseModel):
    """A question for the agent, about one of the tenant's notices or about the law."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)
    ]
    notice_id: UUID | None = None


class ApprovalCreate(BaseModel):
    """The user's decision on the step the agent waits for."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    tool: Tool  # must be the one that waits, so an old screen cannot approve something else
    approved: bool


class StepTaken(BaseModel):
    """What one tool call did."""

    model_config = ConfigDict(frozen=True)

    tool: Tool
    arguments: dict[str, Any]
    outcome: ToolOutcome


class StepRead(StepTaken):
    """One tool call of a run."""

    number: int
    summary: str


class RunSourceRead(BaseModel):
    """A cited source: a passage of law, the user's notice, or a result worked out by code."""

    model_config = ConfigDict(frozen=True)

    number: int
    kind: Literal["law", "notice", "worked_out"]
    document_id: UUID | None  # None for a result worked out by code
    title: str
    hierarchy: dict[str, str]
    text: str
    page: int | None
    line_boxes: list[LineBoxRead]


class RunAnswerRead(BaseModel):
    """A checked answer or a refusal."""

    model_config = ConfigDict(frozen=True)

    language: Language
    tax_year: int
    tax_year_assumed: bool
    claims: list[ClaimRead]
    sources: list[RunSourceRead]
    later_amendments: list[AmendmentRead]
    court_rulings: list[RulingRead]
    refusal: RefusalReason | None
    clarifying_question: str | None


class RunSummary(BaseModel):
    """An agent run in a list. The question is masked."""

    model_config = ConfigDict(frozen=True, from_attributes=True)

    id: UUID
    question: str
    notice_id: UUID | None
    status: AgentStatus
    created_at: datetime


class RunRead(BaseModel):
    """An agent run as its owner sees it."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    question: str
    notice_id: UUID | None
    status: AgentStatus
    waiting_for: Tool | None
    steps: list[StepRead]
    answer: RunAnswerRead | None
    draft_reply: DraftReply | None
    stopped: Literal["steps", "cost"] | None  # a limit ended the run early
    cost_usd: float | None  # API-equivalent estimate; local models cost nothing
    created_at: datetime
    disclaimer: str = DISCLAIMER


class StoredResult(BaseModel):
    """What is kept of a finished run. Masked."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    language: Language
    tax_year: int
    tax_year_assumed: bool
    claims: list[dict[str, Any]]
    sources: list[dict[str, Any]]
    refusal: RefusalReason | None
    clarifying_question: str | None
    stopped: Literal["steps", "cost"] | None
    steps: int
    tokens_in: int
    tokens_out: int
    cost_usd: float
    finished_on: date
