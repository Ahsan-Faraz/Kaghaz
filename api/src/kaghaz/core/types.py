"""Domain value types.

NewTypes stop a user id being passed where a tenant id is expected.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import NamedTuple, NewType
from uuid import UUID

FIRST_TAX_YEAR = 2003  # the Income Tax Ordinance, 2001 came into force on 1 July 2002
LAST_TAX_YEAR = 2099
_FIRST_MONTH = 7

TenantId = NewType("TenantId", UUID)
UserId = NewType("UserId", UUID)


class NamedSpan(NamedTuple):
    """A person (PER), firm (ORG) or place (LOC) a model found in a text."""

    label: str
    start: int
    end: int
    score: float


@dataclass(frozen=True, slots=True, order=True)
class TaxYear:
    """A Pakistani tax year, named after the year it ends in.

    Tax year 2027 runs from 1 July 2026 to 30 June 2027 (Income Tax Ordinance, section 74).
    """

    value: int

    def __post_init__(self) -> None:
        """Reject numbers that cannot be a tax year under the 2001 Ordinance."""
        if not FIRST_TAX_YEAR <= self.value <= LAST_TAX_YEAR:
            raise ValueError(f"not a tax year: {self.value}")

    @classmethod
    def containing(cls, day: date) -> TaxYear:
        """The tax year a date falls in."""
        return cls(day.year + (day.month >= _FIRST_MONTH))

    @property
    def start(self) -> date:
        """1 July of the year before."""
        return date(self.value - 1, _FIRST_MONTH, 1)

    @property
    def end(self) -> date:
        """30 June."""
        return date(self.value, _FIRST_MONTH, 1) - timedelta(days=1)

    def __str__(self) -> str:
        """The number, as used in ``tax year 2027``."""
        return str(self.value)
