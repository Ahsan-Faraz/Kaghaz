"""What Kaghaz has to know about a salary before it can name a figure, and what is missing."""

from collections.abc import Callable
from decimal import Decimal
from enum import StrEnum
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

_MONTHS = 12
Period = Literal["month", "year"]
Amount = Decimal | None
_MAX = 10**10


class Topic(StrEnum):
    """The questions that code answers from the rate table and the medical rule."""

    SALARY_TAX = "salary_tax"
    MEDICAL_ALLOWANCE_TAX = "medical_allowance_tax"
    MEDICAL_COVER_TAX = "medical_cover_tax"  # treatment or repaid bills, not an allowance
    MEDICAL_EXEMPTION = "medical_exemption"  # how much is tax free, for a given salary


class Fact(StrEnum):
    """A fact that can be asked for. The values are the field names of :class:`SalaryFacts`."""

    SALARY_AMOUNT = "salary_amount"
    SALARY_PERIOD = "salary_period"
    MEDICAL_ALLOWANCE = "medical_allowance"
    MEDICAL_COVER = "medical_cover"
    MEDICAL_AMOUNT = "medical_amount"
    BASIC_SALARY = "basic_salary"


class SalaryFacts(BaseModel):
    """Facts the user has given. ``None`` means not given yet.

    All amounts are for the same period: ``salary_period``, or a month if only the allowance is
    asked about. The browser sends them back with each reply, so nothing is stored.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    topic: Topic
    salary_amount: Amount = Field(default=None, gt=0, le=_MAX)
    salary_period: Period | None = None
    medical_allowance: bool | None = Field(default=None, description="Part of the salary?")
    medical_cover: bool | None = Field(
        default=None, description="Employer gives free treatment or repays medical bills?"
    )
    medical_amount: Amount = Field(default=None, ge=0, le=_MAX)
    basic_salary: Amount = Field(default=None, gt=0, le=_MAX)
    cover_amount: Amount = Field(
        default=None, gt=0, le=_MAX, description="Treatment or bills the employer pays"
    )

    @model_validator(mode="after")
    def _parts_fit_the_whole(self) -> Self:
        parts = (self.medical_amount or 0) + (self.basic_salary or 0)
        if self.salary_amount is not None and parts > self.salary_amount:
            raise ValueError("basic salary and medical allowance are more than the whole salary")
        return self

    @property
    def yearly_salary(self) -> Decimal:
        """The salary for the whole tax year."""
        return self.yearly(self.salary_amount)

    def yearly(self, amount: Decimal | None) -> Decimal:
        """An amount for the whole tax year."""
        return (amount or Decimal(0)) * (1 if self.salary_period == "year" else _MONTHS)


def next_fact(facts: SalaryFacts, tax_on: Callable[[Decimal], Decimal]) -> Fact | None:
    """The one fact to ask for next, or ``None`` when the answer no longer depends on any.

    Args:
        facts: What is known.
        tax_on: The tax on a yearly income, from the law in force.

    Returns:
        A fact is only asked for if it can change the answer: nobody is asked about a medical
        allowance when the tax is zero with or without it.
    """
    if facts.topic in {Topic.MEDICAL_COVER_TAX, Topic.MEDICAL_EXEMPTION}:
        return None  # the conditions are part of the answer
    if facts.topic is Topic.MEDICAL_ALLOWANCE_TAX:
        return _first_missing(facts, Fact.MEDICAL_COVER)
    missing = _first_missing(facts, Fact.SALARY_AMOUNT, Fact.SALARY_PERIOD)
    if missing:
        return missing
    if facts.medical_allowance is False or tax_on(facts.yearly_salary) == 0:
        return None
    if facts.medical_cover and facts.medical_allowance:
        return None  # all of the allowance is taxed, whatever its size
    return _first_missing(
        facts, Fact.MEDICAL_ALLOWANCE, Fact.MEDICAL_COVER, Fact.MEDICAL_AMOUNT, Fact.BASIC_SALARY
    )


def _first_missing(facts: SalaryFacts, *order: Fact) -> Fact | None:
    return next((fact for fact in order if getattr(facts, fact.value) is None), None)


class Choice(BaseModel):
    """One button under a question."""

    model_config = ConfigDict(frozen=True)

    label: str
    value: bool | Period


class FactNeeded(BaseModel):
    """One short question to the user, asked before any figure is given."""

    model_config = ConfigDict(frozen=True)

    fact: Fact
    question: str
    why: str
    choices: list[Choice] = Field(description="Empty: the reply is an amount in rupees")
    facts: SalaryFacts = Field(description="Send these back with the reply filled in")
