from datetime import date

import pytest

from kaghaz.core.types import TaxYear
from kaghaz.rag.timefilter import choose_tax_year, find_tax_years

pytestmark = pytest.mark.unit
TODAY = date(2026, 12, 22)


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("What is the rate for tax year 2026?", [2026]),
        ("freelancers ka tax rate 2023 mein kya tha?", [2023]),
        ("Rate for the year 2025-26", [2026]),
        ("Rate for 2025-2026", [2026]),
        ("I sold a plot in August 2025", [2026]),
        ("I sold a plot in March 2026", [2026]),
        ("sold on 15.08.2026", [2027]),
        ("sold on 2026-06-30", [2026]),
        ("What did the Finance Act 2026 change?", [2027]),
        ("ٹیکس سال ۲۰۲۶ میں شرح کیا تھی؟", [2026]),
        ("جولائی 2025 میں پلاٹ خریدا", [2026]),
        ("pichle saal property par tax kitna tha?", [2026]),
        ("پچھلے سال شرح کیا تھی؟", [2026]),
        ("Compare 2026 and 2027 rates", [2026, 2027]),
        ("Section 114 of the Income Tax Ordinance, 2001", []),
        ("انکم ٹیکس آرڈیننس 2001 کیا ہے؟", []),
        ("Is SRO 350(I)/2024 in force?", []),
        ("I paid Rs. 2026 in tax", []),
        ("mujhe 2026 rupees ka notice aya", []),
        ("What is the sales tax rate?", []),
        ("Mughal land revenue in 1650 or 2150", []),
    ],
)
def test_tax_years_are_read_from_questions(question: str, expected: list[int]) -> None:
    assert [y.value for y in find_tax_years(question, today=TODAY)] == expected


def test_current_tax_year_is_used_and_marked_as_assumed() -> None:
    before = choose_tax_year("What is the rate?", today=date(2026, 6, 30))
    after = choose_tax_year("What is the rate?", today=date(2026, 7, 1))

    assert (before.year.value, after.year.value) == (2026, 2027)
    assert after.assumed
    assert not choose_tax_year("rate in 2026?", today=TODAY).assumed


def test_tax_year_covers_july_to_june() -> None:
    year = TaxYear(2027)

    assert (year.start, year.end) == (date(2026, 7, 1), date(2027, 6, 30))
    assert TaxYear.containing(year.start) == TaxYear.containing(year.end) == year
    with pytest.raises(ValueError, match="not a tax year"):
        TaxYear(1999)
