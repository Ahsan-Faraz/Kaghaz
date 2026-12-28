"""Golden case and eval report models."""

import json
from collections import Counter
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Language = Literal["en", "ur", "roman_ur"]


class Passage(BaseModel):
    """Where the answer is, independent of chunk ids (which change on every re-chunk).

    A retrieved chunk matches when it comes from the named law (any edition), sits in the named
    section or schedule division, and contains the phrase.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    law: str = Field(min_length=5, description="Start of the document title")
    section: str | None = None
    schedule: str | None = None
    part: str | None = None
    division: str | None = None
    contains: str = Field(min_length=3)

    def same_place(self, *, title: str, hierarchy: dict[str, str]) -> bool:
        """Whether a chunk sits in this section or division, in any edition of the law."""
        place = {
            "section": self.section,
            "schedule": self.schedule,
            "part": self.part,
            "division": self.division,
        }
        if self.schedule is None and "schedule" in hierarchy:
            return False  # paragraph 7E of a schedule is not section 7E
        return title.startswith(self.law) and all(
            hierarchy.get(k) == v for k, v in place.items() if v is not None
        )

    def matches(self, *, title: str, hierarchy: dict[str, str], text: str) -> bool:
        """Whether a chunk is this passage."""
        return (
            self.same_place(title=title, hierarchy=hierarchy)
            and self.contains.casefold() in text.casefold()
        )


class GoldenCase(BaseModel):
    """One question with its expected evidence."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z0-9-]+$")
    asked_as: Literal["question", "task"] = "question"  # a task goes to the agent
    question: str = Field(min_length=5)
    language: Language
    tax_year: int | None = None
    expected_answer: list[str]
    expected_passages: list[Passage]
    should_refuse: bool = False
    tags: list[str]
    reviewed: bool = False  # true only once a tax professional has checked the case

    @model_validator(mode="after")
    def _evidence_matches_refusal(self) -> Self:
        if self.should_refuse == bool(self.expected_passages):
            raise ValueError("a case has expected passages exactly when it should be answered")
        return self


def load_golden(path: Path) -> list[GoldenCase]:
    """Read and validate a JSONL golden set.

    Raises:
        ValueError: If two cases share an id or a line is invalid.
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    cases = [GoldenCase.model_validate(json.loads(line)) for line in lines if line.strip()]
    repeated = [case_id for case_id, n in Counter(c.id for c in cases).items() if n > 1]
    if repeated:
        raise ValueError(f"duplicate golden case ids: {repeated}")
    return cases
