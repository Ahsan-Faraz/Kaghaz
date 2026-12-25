import tomllib
from pathlib import Path

import pytest
from pydantic import ValidationError

from kaghaz_worker.judgments import JudgmentManifest, load_judgments

pytestmark = pytest.mark.unit
ENTRY = """
[[judgment]]
file = "case.pdf"
title = "Sample Mills v. Federation of Pakistan"
court = "lahore_high_court"
case_no = "W.P. 1/2021"
decided_on = 2021-03-02
pages = "1, 6-8"
topics = ["audit"]
source_url = "https://example.com/case.pdf"
"""


def test_pages_are_read_as_numbers() -> None:
    (entry,) = JudgmentManifest.model_validate(tomllib.loads(ENTRY)).judgment

    assert entry.kept_pages == [1, 6, 7, 8]


@pytest.mark.parametrize(
    ("field", "value"),
    [("file", "../x.pdf"), ("court", "moot_court"), ("pages", "all"), ("topics", [])],
)
def test_a_wrong_entry_is_refused(field: str, value: object) -> None:
    data = tomllib.loads(ENTRY)
    data["judgment"][0][field] = value

    with pytest.raises(ValidationError):
        JudgmentManifest.model_validate(data)


def test_the_published_list_is_valid_and_has_no_double_file() -> None:
    entries = load_judgments(Path(__file__).parents[2] / "data" / "judgments.toml")

    assert len({e.file for e in entries}) == len({str(e.source_url) for e in entries}) == 38
