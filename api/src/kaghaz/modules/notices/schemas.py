"""Pydantic models for notices: what the model fills in, what is stored, what the API returns."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from kaghaz.core.enums import NoticeStatus, RiskLevel
from kaghaz.modules.chat.schemas import RulingRead
from kaghaz.rag.language import Language

Law = Literal["income_tax", "sales_tax", "federal_excise", "customs", "other"]


class NoticeType(StrEnum):
    """What a notice is for."""

    RETURN_NOT_FILED = "return_not_filed"
    AMENDMENT_SHOW_CAUSE = "amendment_show_cause"
    INFORMATION_REQUEST = "information_request"
    AUDIT = "audit"
    RECOVERY = "recovery"
    PENALTY = "penalty"
    WITHHOLDING_DEFAULT = "withholding_default"
    SALES_TAX_ASSESSMENT = "sales_tax_assessment"
    OTHER = "other"


class DraftFields(BaseModel):
    """What the model reads from a masked notice. Not trusted before ``check_fields``."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    notice_type: NoticeType
    law: Law
    issuing_office: str | None
    section_invoked: list[str]
    tax_year: int | None
    issue_date: date | None
    deadline: date | None
    days_allowed: int | None
    amount_demanded_pkr: Decimal | None
    required_actions: list[str]
    documents_requested: list[str]


class NoticeFields(BaseModel):
    """Checked fields: every date, amount, year and section really is printed in the notice."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    notice_type: NoticeType
    law: Law
    issuing_office: str | None
    section_invoked: list[str]
    tax_year: int | None
    issue_date: date | None
    deadline: date | None
    # True when the notice only gives a number of days: they are counted from its date, although
    # the law may count from the day it was received.
    deadline_counted: bool
    amount_demanded_pkr: Decimal | None
    required_actions: list[str]
    documents_requested: list[str]
    not_confirmed: list[str]  # fields the model filled in with something the notice does not say


class NoticeLineBox(BaseModel):
    """Where a cited line is printed, in PDF points."""

    model_config = ConfigDict(extra="forbid", frozen=True, from_attributes=True)

    page: int
    bbox: tuple[float, float, float, float]


class NoticeSource(BaseModel):
    """A cited section of law, or the notice itself (``is_notice``)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    number: int
    is_notice: bool
    document_id: UUID
    title: str | None
    section: str | None
    page: int
    line_boxes: list[NoticeLineBox]


class ExplanationClaim(BaseModel):
    """One checked sentence of the explanation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str
    citations: list[int]
    condition: str | None


class NoticeContent(BaseModel):
    """What is stored for a notice, with placeholders instead of personal details."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    fields: NoticeFields
    explanation: list[ExplanationClaim]  # empty when no sentence passed the check
    sources: list[NoticeSource]
    law_tax_year: int  # edition of the law used in the explanation
    truncated: bool  # the notice was too long to read completely


class NoticeCreate(BaseModel):
    """Read an uploaded document as a notice (again)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    document_id: UUID
    language: Language = Field(default="en", description="Language of the explanation")


class NoticeSummary(BaseModel):
    """A notice in a list. Holds no personal details."""

    model_config = ConfigDict(frozen=True, from_attributes=True)

    id: UUID
    document_id: UUID
    status: NoticeStatus
    language: Language
    risk_level: RiskLevel | None
    error_code: str | None
    created_at: datetime
    # Known once the notice has been read:
    notice_type: NoticeType | None = None
    deadline: date | None = None
    days_left: int | None = None  # negative when the deadline has passed


class NoticeRead(NoticeSummary):
    """A notice for the tenant that owns it, with the original personal details."""

    content: NoticeContent | None
    court_rulings: list[RulingRead]  # to be read first: a section the notice names is void


class DraftReply(BaseModel):
    """A reply to complete and check by hand. Kaghaz never sends it."""

    model_config = ConfigDict(frozen=True)

    status: Literal["draft"] = "draft"
    text: str
