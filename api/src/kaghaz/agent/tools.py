"""The tools the model can choose from: their arguments, and when to use them.

The model only fills in a form. Whether a tool may run is decided in ``security.permissions``.
There is no notice id among the arguments: a run works on the notice the user picked, so no text
in a document can point the agent at another one.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from kaghaz.agent.unchanged import Unchanged
from kaghaz.rag.schemas import RetrievedChunk
from kaghaz.security.permissions import Tool

LawName = Literal["income_tax", "sales_tax", "federal_excise", "customs"]
LAW_TITLES: dict[LawName, str] = {
    "income_tax": "Income Tax Ordinance",
    "sales_tax": "Sales Tax Act",
    "federal_excise": "Federal Excise Act",
    "customs": "Customs Act",
}
NOTICE_TOOLS = frozenset({Tool.EXTRACT_NOTICE, Tool.DRAFT_REPLY})
# Ollama turns the pattern into a grammar and knows neither \d nor \( there.
_Section = Annotated[str, Field(pattern=r"^[0-9]{1,3}[A-Z]{0,3}([(][0-9]{1,2}[A-Z]{0,2}[)])?$")]


class _Action(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SearchLaw(_Action):
    """Find passages of tax law about a topic: a rate, a duty, a penalty or a time limit.

    Use it when you do not know the section number. Write `query` as one full English question.
    """

    tool: Literal["search_law"]
    query: str = Field(min_length=3, max_length=300)
    tax_year: int | None


class GetSection(_Action):
    """Read one section of a law by its number, such as 153 or 122(9).

    Use it when the question or the notice names the section.
    """

    tool: Literal["get_section"]
    law: LawName
    section: _Section
    tax_year: int | None


class CompareVersions(_Action):
    """Show what changed in one section between two tax years.

    Use it only when the question asks what changed or compares two years.
    """

    tool: Literal["compare_versions"]
    law: LawName
    section: _Section
    year_a: int
    year_b: int


class ExtractNotice(_Action):
    """Read the attached notice: its type, sections, dates, deadline, amount and demands.

    Use it first whenever the question is about the notice.
    """

    tool: Literal["extract_notice"]


class CalculateDeadline(_Action):
    """Count days from a date and say how many are left from today.

    Use it when a period such as "30 days from the date of the order" must become a date.
    Not needed for a deadline the notice already gives.
    """

    tool: Literal["calculate_deadline"]
    issue_date: date
    days: int = Field(ge=1, le=365)


class DraftReply(_Action):
    """Prepare a draft reply to the attached notice. A person must approve it first.

    Use it only when the user asks for a reply, and after `extract_notice`.
    """

    tool: Literal["draft_reply"]


class Finish(_Action):
    """Stop using tools and write the answer from what has been found."""

    tool: Literal["finish"]


type Action = (
    SearchLaw | GetSection | CompareVersions | ExtractNotice | CalculateDeadline | DraftReply
)
_MODELS: dict[Tool, type[BaseModel]] = {
    Tool.SEARCH_LAW: SearchLaw,
    Tool.GET_SECTION: GetSection,
    Tool.COMPARE_VERSIONS: CompareVersions,
    Tool.EXTRACT_NOTICE: ExtractNotice,
    Tool.CALCULATE_DEADLINE: CalculateDeadline,
    Tool.DRAFT_REPLY: DraftReply,
}


CHOSEN: TypeAdapter[Action | Finish] = TypeAdapter(
    Annotated[Action | Finish, Field(discriminator="tool")]
)


class Decision(BaseModel):
    """The model's choice of the next step.

    Naming what is missing comes first: a small model that picks a tool at once stops too early.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    reply_wanted: bool  # the user asked for a reply to the notice to be written
    still_needed: str = Field(max_length=200)
    action: Annotated[Action | Finish, Field(discriminator="tool")]


@dataclass(frozen=True, slots=True)
class ToolResult:
    """What a tool found.

    ``summary`` is short and masked: the model plans with it and the user sees it as a step.
    ``sources`` are what the answer may cite. ``years`` are tax years the tool brought up, which
    later tools may then use; the first one replaces an assumed tax year. ``unchanged`` is set when
    a comparison found no difference.
    """

    summary: str
    sources: list[RetrievedChunk] = field(default_factory=list)
    ok: bool = True
    years: list[int] = field(default_factory=list)
    unchanged: Unchanged | None = None


class NoticeTools(Protocol):
    """Tools for the notice of this run. Implemented above this layer, where notices live."""

    async def extract_notice(self) -> ToolResult:
        """The stored, masked reading of the notice."""
        ...

    async def draft_reply(self) -> ToolResult:
        """Prepare a draft. Only called after a person approved it."""
        ...


def describe(tools: list[Tool]) -> str:
    """The tools for the prompt, from their docstrings."""
    return "\n".join(f"- `{tool.value}`: {_doc(_MODELS[tool])}" for tool in tools)


def _doc(model: type[BaseModel]) -> str:
    return " ".join((model.__doc__ or "").split())
