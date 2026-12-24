from dataclasses import replace

import pytest

from kaghaz.core.enums import FailedStage
from kaghaz.modules.feedback.cause import Evidence, find_quote, suggest_cause

pytestmark = pytest.mark.unit
FINE = Evidence(
    used_year=2027, right_year=2027, should_refuse=False, in_right_edition=True, was_found=True
)


@pytest.mark.parametrize(
    ("evidence", "cause"),
    [
        (FINE, FailedStage.WRITING),
        (replace(FINE, was_found=False), FailedStage.SEARCH),
        (replace(FINE, used_year=2026, was_found=False), FailedStage.TAX_YEAR),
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
