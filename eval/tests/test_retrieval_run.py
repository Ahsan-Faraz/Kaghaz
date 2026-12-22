import uuid
from pathlib import Path

import pytest

from kaghaz.rag.schemas import RetrievedChunk
from kaghaz_eval.retrieval_run import check_years, rank_of, uses_right_version
from kaghaz_eval.schemas import GoldenCase, Passage, load_golden

pytestmark = pytest.mark.unit
RATE = Passage(law="Synthetic Act", section="5", contains="rate")


def _hit(section: str, first: int, last: int | None) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title="Synthetic Act, 1990",
        hierarchy={"section": section},
        text="the rate",
        page_start=1,
        page_end=1,
        score=1.0,
        tax_year_from=first,
        tax_year_to=last,
    )


def _case(year: int | None) -> GoldenCase:
    return GoldenCase(
        id="x",
        question="What is the rate?",
        language="en",
        tax_year=year,
        expected_answer=["x"],
        expected_passages=[RATE],
        tags=["tax-year"],
    )


OLD, NEW, OTHER = _hit("5", 2026, 2026), _hit("5", 2027, None), _hit("6", 2026, None)


def test_a_passage_from_the_wrong_edition_is_not_a_match() -> None:
    assert rank_of(RATE, [NEW, OLD], 2026) == 2
    assert rank_of(RATE, [NEW, OLD]) == 1
    assert rank_of(RATE, [NEW], 2026) is None


def test_right_version_looks_at_the_first_hit_from_the_right_place() -> None:
    assert uses_right_version(_case(2026), [OTHER, OLD, NEW]) is True
    assert uses_right_version(_case(2026), [OTHER, NEW, OLD]) is False
    assert uses_right_version(_case(2026), [OTHER]) is False
    assert uses_right_version(_case(None), [OLD]) is None


def test_the_tax_year_of_every_golden_question_is_read_correctly() -> None:
    cases = load_golden(Path(__file__).resolve().parents[1] / "golden.jsonl")

    assert [y for y in check_years(cases) if y.expected != y.found] == []
