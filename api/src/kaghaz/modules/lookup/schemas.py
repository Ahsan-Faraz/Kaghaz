"""What another program may ask for, and what it gets back."""

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from kaghaz.core.enums import NoticeStatus, RiskLevel
from kaghaz.core.types import FIRST_TAX_YEAR, LAST_TAX_YEAR
from kaghaz.modules.chat.schemas import DISCLAIMER
from kaghaz.modules.notices.schemas import NoticeFields


class LawSearch(BaseModel):
    """A question about published law."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    query: str = Field(min_length=3, max_length=300, description="Best as one English question")
    tax_year: int | None = Field(
        default=None,
        ge=FIRST_TAX_YEAR,
        le=LAST_TAX_YEAR,
        description="Without it: the year named in the query, else the current one",
    )


class PassageRead(BaseModel):
    """A passage of published law, word for word."""

    model_config = ConfigDict(frozen=True)

    document_title: str
    text: str  # its first line names the place in the law
    page_start: int
    page_end: int
    later_amendments: list[str]  # "Finance Act, 2026 (from tax year 2027)"


class WarningRead(BaseModel):
    """A court struck down a provision the law book still prints."""

    model_config = ConfigDict(frozen=True)

    text: str
    source_url: str  # the official copy
    page: int


class LawRead(BaseModel):
    """Passages in force for one tax year. None: the stored law has nothing for it."""

    model_config = ConfigDict(frozen=True)

    tax_year: int
    tax_year_assumed: bool  # nobody named a year, so the current one was used
    passages: list[PassageRead]
    more: bool  # the section goes on after the last passage
    court_rulings: list[WarningRead]  # to be read first
    disclaimer: str = DISCLAIMER


class NoticeItem(BaseModel):
    """A notice to choose from. File names are left out: they can hold a client's name."""

    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: UUID
    status: NoticeStatus
    risk_level: RiskLevel | None
    created_at: datetime


class NoticeExplained(BaseModel):
    """A read notice. Personal details stay placeholders such as ``[NAME_1]``."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    fields: NoticeFields
    explanation: list[str]
    days_left: int | None  # negative when the deadline has passed
    today: date
    law_tax_year: int  # edition of the law used in the explanation
    truncated: bool
    court_rulings: list[WarningRead]
    disclaimer: str = DISCLAIMER
