"""Inputs of a calculation must be stated somewhere."""

from datetime import date

import pytest

from kaghaz.agent.grounding import states_date, states_number

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("number", "text"),
    [
        (30, "within thirty days of the order"),
        (30, "within 30 days"),
        (30, "۳۰ دن کے اندر"),
        (120, "within one hundred and twenty days"),
        (45, "forty-five days"),
        (15, "15 din"),
    ],
)
def test_number_is_found_as_written(number: int, text: str) -> None:
    assert states_number(number, [text])


@pytest.mark.parametrize(
    ("number", "text"),
    [
        (30, "on 10 December 2026"),
        (30, "Rs 30,000"),
        (30, "130 days"),
        (30, "thirty-one days"),
        (6, "sixty days"),
        (20, "one hundred and twenty-five days"),
    ],
)
def test_other_numbers_do_not_count(number: int, text: str) -> None:
    assert not states_number(number, [text])


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("received on 10 December 2026", True),
        ("Date: 10-12-2026", True),
        ("on 1 December 2026", False),
        ("on 10 December", False),
    ],
)
def test_date_needs_its_day_and_year(text: str, found: bool) -> None:
    assert states_date(date(2026, 12, 10), [text]) is found
