from pathlib import Path

import pytest

from kaghaz.privacy.pii import MaskedText, mask_document
from kaghaz_eval.metrics.privacy import precision, recall, score_masking
from kaghaz_eval.notices import (
    load_notices,
    make_hard_holdout_notices,
    make_hard_notices,
    make_notices,
)

pytestmark = pytest.mark.unit
FILE = Path(__file__).parents[2] / "data" / "synthetic_notices" / "notices.jsonl"


def test_the_committed_notices_are_the_generated_ones() -> None:
    assert load_notices(FILE) == [
        *make_notices(),
        *make_hard_notices(),
        *make_hard_holdout_notices(),
    ]


def test_every_identifier_is_obviously_invented() -> None:
    values = [i.value for c in make_notices() for i in c.pii if i.kind in ("CNIC", "NTN", "STRN")]

    assert values
    assert all(value.startswith("00") for value in values)


def test_a_half_masked_name_counts_as_leaked() -> None:
    case = make_notices()[1]
    name = next(item.value for item in case.pii if item.kind == "NAME")
    first, last = name.split()
    text = mask_document(case.text).text + f"\nDear {last}"

    score = score_masking(case, MaskedText(text, {"[NAME_1]": "Income Tax Ordinance"}))

    assert first not in text
    assert [item.value for item in score.leaked] == [name]
    assert recall([score]) < 1
    assert precision([score]) == 0


@pytest.mark.security
def test_no_labelled_detail_gets_through_masking() -> None:
    """Regression guard: letters with labels, titles or an address block stay fully masked."""
    scores = [score_masking(case, mask_document(case.text)) for case in make_notices()]

    assert [item for score in scores for item in score.leaked] == []
    assert precision(scores) >= 0.95
