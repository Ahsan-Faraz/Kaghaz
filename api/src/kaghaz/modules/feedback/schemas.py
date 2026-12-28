"""Request and response models for reported answers."""

from datetime import datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from kaghaz.core.enums import FailedStage, ReportStatus
from kaghaz.modules.agent.schemas import StepTaken
from kaghaz.modules.chat.recent import SeenPassage
from kaghaz.rag.language import Language
from kaghaz.rag.schemas import RefusalReason

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
Quote = Annotated[str, StringConstraints(strip_whitespace=True, min_length=8, max_length=300)]


class ReportCreate(BaseModel):
    """Report a recent answer, or the answer of a task, as wrong."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    answer_id: UUID | None = None
    run_id: UUID | None = None
    comment: Text | None = None

    @model_validator(mode="after")
    def _one_answer(self) -> Self:
        if (self.answer_id is None) == (self.run_id is None):
            raise ValueError("give either answer_id or run_id")
        return self


class ReportCreated(BaseModel):
    """Receipt for a report."""

    model_config = ConfigDict(frozen=True)

    id: UUID


class Correction(BaseModel):
    """What the answer should have been, and the words in the law that prove it."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    should_refuse: bool = False  # the law does not cover the question
    correct_answer: Text | None = None
    law_quote: Quote | None = None  # copied from the printed law, or from the notice
    tax_year: int = Field(ge=1980, le=2100)

    @model_validator(mode="after")
    def _answer_has_proof(self) -> Self:
        given = (self.correct_answer is not None, self.law_quote is not None)
        if given != (not self.should_refuse,) * 2:
            raise ValueError(
                "give the right answer and the words of the law, or say it should refuse"
            )
        return self


class CauseRead(BaseModel):
    """The stage that most likely failed, and why Kaghaz thinks so."""

    model_config = ConfigDict(frozen=True)

    cause: FailedStage
    reason: str
    found_in: list[str]  # places in the stored law, or the notice, that say the quoted words


class ConfirmCreate(Correction):
    """A reviewer's decision that the answer was wrong."""

    cause: FailedStage
    no_personal_data: Literal[True]  # names are not masked automatically yet


class ReportRead(BaseModel):
    """One report in the review list."""

    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: UUID
    status: ReportStatus
    question_masked: str
    answer_masked: str
    comment_masked: str | None
    language: Language
    tax_year: int
    refusal: RefusalReason | None
    suggested_cause: FailedStage | None
    confirmed_cause: FailedStage | None
    correct_answer: str | None
    notice_id: UUID | None  # a task about a notice; such a mistake makes no test case
    created_at: datetime


class ReportDetail(ReportRead):
    """A report with the passages the answer was written from."""

    passages: list[SeenPassage]
    steps: list[StepTaken] | None  # what the agent did; None for an answer on the Ask page


class TestCaseRead(BaseModel):
    """A line for ``eval/regressions.jsonl``."""

    model_config = ConfigDict(frozen=True)

    case: dict[str, Any]
