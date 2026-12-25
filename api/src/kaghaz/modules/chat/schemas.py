"""Pydantic request and response models for chat."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

from kaghaz.rag.facts import FactNeeded, SalaryFacts
from kaghaz.rag.language import Language
from kaghaz.rag.schemas import RefusalReason

DISCLAIMER = (
    "General information only. Not legal or tax advice. Verify with a qualified tax advisor."
)


class QuestionCreate(BaseModel):
    """A question about tax law, in English, Urdu or Roman Urdu."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)
    ]
    # When answering a question Kaghaz asked: ``needs.facts`` with the reply filled in.
    facts: SalaryFacts | None = None


class ClaimRead(BaseModel):
    """One sentence of the answer and the numbers of the sources that support it."""

    model_config = ConfigDict(frozen=True)

    text: str
    citations: list[int]
    support: Literal["supported", "partial"]
    condition: str | None  # for partial support: a limit the sentence leaves out, in English


class LineBoxRead(BaseModel):
    """One line to highlight: page number and [x0, y0, x1, y1] in PDF points from the top left."""

    model_config = ConfigDict(from_attributes=True, frozen=True)

    page: int
    bbox: tuple[float, float, float, float]


class SourceRead(BaseModel):
    """A cited passage. ``number`` is what citations refer to."""

    model_config = ConfigDict(frozen=True)

    number: int
    chunk_id: UUID
    document_id: UUID
    document_title: str
    source_version: str | None
    hierarchy: dict[str, str]
    text: str
    page_start: int
    page_end: int
    line_boxes: list[LineBoxRead]


class AmendmentRead(BaseModel):
    """A later Finance Act changed a cited provision."""

    model_config = ConfigDict(frozen=True)

    act_title: str
    from_tax_year: int


class RulingRead(BaseModel):
    """A court struck down a provision the question or the answer is about."""

    model_config = ConfigDict(from_attributes=True, frozen=True)

    text: str  # in the language of the question
    decided_on: date
    source_url: str  # the official copy
    page: int
    document_id: UUID | None  # the judgment in the library, if it is installed


class AnswerRead(BaseModel):
    """A checked answer, a question for a missing fact, or a refusal."""

    model_config = ConfigDict(frozen=True)

    answer_id: UUID  # quote it to report the answer as wrong, within a day
    language: Language
    tax_year: int
    tax_year_assumed: bool
    claims: list[ClaimRead]
    sources: list[SourceRead]
    later_amendments: list[AmendmentRead]
    court_rulings: list[RulingRead]  # to be read before the answer
    refusal: RefusalReason | None
    clarifying_question: str | None
    needs: FactNeeded | None  # one missing fact to ask the user for; there is no answer yet
    disclaimer: str = DISCLAIMER
