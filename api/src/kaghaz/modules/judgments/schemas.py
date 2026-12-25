"""Judgment request/response models."""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from kaghaz.core.enums import CaseTopic, Court, LawCode

CaseScope = Literal["all", "published", "own"]


class LineBox(BaseModel):
    """One line to highlight: page number and [x0, y0, x1, y1] in PDF points from the top left."""

    model_config = ConfigDict(from_attributes=True, frozen=True)

    page: int
    bbox: tuple[float, float, float, float]


class CaseSection(BaseModel):
    """A section the judgment mentions, and how often."""

    model_config = ConfigDict(frozen=True)

    law: LawCode | None
    number: str
    count: int


class CasePassageRead(BaseModel):
    """The court's own words, and where they are printed."""

    model_config = ConfigDict(from_attributes=True, frozen=True)

    passage_id: UUID
    paragraph: str | None
    text: str
    page_start: int
    page_end: int
    line_boxes: list[LineBox]


class CaseRead(BaseModel):
    """A judgment, with matching passages when a question was asked."""

    model_config = ConfigDict(frozen=True)

    document_id: UUID
    title: str
    court: Court | None
    case_no: str | None
    decided_on: date | None
    topics: list[CaseTopic]
    sections: list[CaseSection]
    note: str | None
    source_url: str | None
    page_count: int
    first_page: int  # where the judgment starts in the file
    is_published: bool
    facts_checked: bool  # False: court, number, date and topics were read by rules only
    passages: list[CasePassageRead]


class CaseSearch(BaseModel):
    """A question about past cases. Sent as a body: addresses end up in server logs."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    question: str = Field(min_length=2, max_length=300)
    court: Court | None = None
    topic: CaseTopic | None = None
    section: str | None = Field(default=None, max_length=20)
    scope: CaseScope = "all"
    limit: int = Field(default=20, ge=1, le=50)


class CaseFactsUpdate(BaseModel):
    """What a person read from a case file. Replaces what the rules found."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    court: Court | None
    case_no: str | None = Field(max_length=80)
    decided_on: date | None
    topics: list[CaseTopic] = Field(max_length=4)
