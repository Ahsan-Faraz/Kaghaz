import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from kaghaz_eval.metrics.retrieval import ndcg_at, recall_at, reciprocal_rank, summarise
from kaghaz_eval.schemas import GoldenCase, Passage, load_golden

pytestmark = pytest.mark.unit
GOLDEN = Path(__file__).resolve().parents[1] / "golden.jsonl"


def test_recall_counts_passages_within_k() -> None:
    assert recall_at([1, 7, None, 5], 5) == 0.5


def test_reciprocal_rank_uses_the_best_passage() -> None:
    assert reciprocal_rank([None, 4, 2]) == 0.5
    assert reciprocal_rank([None]) == 0.0


def test_ndcg_is_one_for_a_perfect_ranking_and_lower_otherwise() -> None:
    assert ndcg_at([1, 2], 10) == pytest.approx(1.0)
    assert 0 < ndcg_at([3], 10) < 1
    assert ndcg_at([11], 10) == 0.0


def test_summary_averages_cases_equally() -> None:
    scores = summarise([[1], [None]])

    assert (scores.recall_at_5, scores.mrr) == (0.5, 0.5)
    with pytest.raises(ValueError, match="no cases"):
        summarise([])


def test_passage_needs_law_place_and_phrase() -> None:
    passage = Passage(law="Synthetic Act", section="5", contains="thirty days")
    chunk = {"title": "Synthetic Act, 1990 (2026)", "hierarchy": {"section": "5"}}

    assert passage.matches(**chunk, text="within Thirty Days of service")
    assert not passage.matches(**chunk, text="within sixty days")
    assert not passage.matches(
        title="Synthetic Act, 1990",
        hierarchy={"section": "5", "schedule": "FIRST"},
        text="thirty days",
    )
    assert not passage.matches(
        title="Synthetic Act, 1990", hierarchy={"section": "6"}, text="thirty days"
    )


def test_answerable_case_without_evidence_is_rejected() -> None:
    with pytest.raises(ValidationError, match="expected passages"):
        GoldenCase(
            id="x",
            question="What is due?",
            language="en",
            expected_answer=[],
            expected_passages=[],
            tags=[],
        )


def test_golden_set_is_valid_and_covers_every_language_and_refusal() -> None:
    cases = load_golden(GOLDEN)

    assert len(cases) >= 30
    assert {c.language for c in cases} == {"en", "ur", "roman_ur"}
    assert any(c.should_refuse for c in cases)


def test_duplicate_ids_are_rejected(tmp_path: Path) -> None:
    first = GOLDEN.read_text(encoding="utf-8").splitlines()[0]
    json.loads(first)
    path = tmp_path / "golden.jsonl"
    path.write_text(f"{first}\n{first}\n", encoding="utf-8")

    with pytest.raises(ValueError, match="duplicate"):
        load_golden(path)
