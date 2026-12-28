from dataclasses import replace

import pytest

from kaghaz.core.enums import FailedStage
from kaghaz.modules.feedback.cause import (
    Evidence,
    find_quote,
    suggest_cause,
    suggest_notice_cause,
    was_compared,
)

pytestmark = pytest.mark.unit
FINE = Evidence(
    used_years=frozenset({2027}),
    right_year=2027,
    should_refuse=False,
    in_right_edition=True,
    was_found=True,
)


@pytest.mark.parametrize(
    ("evidence", "cause"),
    [
        (FINE, FailedStage.WRITING),
        (replace(FINE, was_found=False), FailedStage.SEARCH),
        (replace(FINE, used_years=frozenset({2025, 2026}), was_found=False), FailedStage.TAX_YEAR),
        (replace(FINE, in_right_edition=False, was_found=False), FailedStage.SOURCE_DATA),
        (replace(FINE, should_refuse=True, in_right_edition=False), FailedStage.WRITING),
    ],
)
def test_the_first_failed_stage_is_suggested(evidence: Evidence, cause: FailedStage) -> None:
    assert suggest_cause(evidence)[0] is cause


def test_quote_is_found_across_line_breaks_case_and_quotation_marks() -> None:
    stored = "the “rate of\ntax” shall be 2.75% of (a)"

    assert find_quote(stored, 'Rate of  tax" shall be 2.75%') == "rate of\ntax” shall be 2.75%"
    assert find_quote(stored, "rate of tax 2.75%") is None
    assert find_quote(stored, "2x75% of (a)") is None  # not read as a pattern


def test_a_task_that_read_two_years_used_the_right_one() -> None:
    both = replace(FINE, used_years=frozenset({2026, 2027}))

    assert suggest_cause(both)[0] is FailedStage.WRITING


@pytest.mark.parametrize(
    ("in_reading", "was_read", "cause"),
    [
        (False, True, FailedStage.SOURCE_DATA),
        (True, False, FailedStage.SEARCH),
        (True, True, FailedStage.WRITING),
    ],
)
def test_words_from_the_notice_point_to_the_reading_or_the_writing(
    *, in_reading: bool, was_read: bool, cause: FailedStage
) -> None:
    assert suggest_notice_cause(in_reading=in_reading, was_read=was_read)[0] is cause


@pytest.mark.parametrize(
    ("title", "section", "known"),
    [
        ("Income Tax Ordinance, 2001 (amended up to 30.06.2026)", "153", True),
        ("Income Tax Ordinance, 2001 (amended up to 30.06.2026)", "152", False),
        ("Sales Tax Act, 1990", "153", False),
        ("Income Tax Ordinance, 2001", None, False),
    ],
)
def test_a_compared_section_counts_as_read(*, title: str, section: str | None, known: bool) -> None:
    compared = [{"law": "income_tax", "section": "153(1)", "year_a": 2026, "year_b": 2027}]

    assert was_compared(compared, title=title, section=section) is known
