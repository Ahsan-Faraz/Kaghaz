import json
from pathlib import Path

import pytest

from kaghaz_eval.answer_run import AnswerResult
from kaghaz_eval.metrics.generation import score_answer
from kaghaz_eval.regressions import (
    RegressionResults,
    add_case,
    code_fingerprint,
    combine,
    gate_problems,
    read_results,
)
from kaghaz_eval.schemas import load_golden

from .test_generation_metrics import _answer, _case

pytestmark = pytest.mark.unit
ROOT = Path(__file__).parents[2]


def _result(text: str | None, *, year: int = 2024) -> AnswerResult:
    case = _case().model_copy(update={"tax_year": year})
    answer = _answer(text)
    return AnswerResult(case, None, answer, score_answer(case, answer))  # type: ignore[arg-type]


def _run(before: RegressionResults, result: AnswerResult) -> RegressionResults:
    return combine(before, [result], fingerprint="f", config={})


RIGHT, WRONG = "The levy is 3%.", "The levy is 4%."


def test_a_fixed_mistake_that_comes_back_fails_the_gate() -> None:
    fixed = _run(RegressionResults(), _result(RIGHT))
    back = _run(_run(fixed, _result(WRONG)), _result(WRONG))  # a second run changes nothing

    assert gate_problems([_case()], fixed, fingerprint="f") == []
    assert "is back" in gate_problems([_case()], back, fingerprint="f")[0]


def test_a_mistake_that_was_never_fixed_does_not_block() -> None:
    results = _run(RegressionResults(), _result(WRONG))

    assert results.cases["x"].problem
    assert gate_problems([_case()], results, fingerprint="f") == []


def test_the_wrong_edition_is_a_failure_even_with_the_right_figure() -> None:
    outcome = _run(RegressionResults(), _result(RIGHT, year=2025)).cases["x"]

    assert outcome.problem == "used tax year 2024 instead of 2025"


def test_stale_missing_and_removed_results_fail_the_gate() -> None:
    results = _run(RegressionResults(), _result(RIGHT))

    assert "code changed" in gate_problems([_case()], results, fingerprint="new")[0]
    assert "no result yet" in gate_problems([_case()], RegressionResults(), fingerprint="")[0]
    assert "removed" in gate_problems([], results, fingerprint="f")[0]


def test_results_survive_saving(tmp_path: Path) -> None:
    results = _run(RegressionResults(), _result(WRONG))
    (tmp_path / "r.json").write_text(results.model_dump_json(), encoding="utf-8")

    assert read_results(tmp_path / "r.json") == results


def test_fingerprint_changes_with_a_prompt_but_not_with_line_endings(tmp_path: Path) -> None:
    prompt = tmp_path / "api/src/kaghaz/prompts/answer.md"
    prompt.parent.mkdir(parents=True)
    prompt.write_bytes(b"one\ntwo")
    first = code_fingerprint(tmp_path)
    prompt.write_bytes(b"one\r\ntwo")
    assert code_fingerprint(tmp_path) == first
    prompt.write_bytes(b"one\nthree")
    assert code_fingerprint(tmp_path) != first


def test_cases_are_checked_before_they_are_added(tmp_path: Path) -> None:
    path = tmp_path / "regressions.jsonl"
    text = _case().model_dump_json()
    add_case(path, text)

    assert [c.id for c in load_golden(path)] == ["x"]
    with pytest.raises(ValueError, match="already"):
        add_case(path, text)
    private = json.loads(text) | {"id": "y", "question": "CNIC 00000-0000000-0 levy?"}
    with pytest.raises(ValueError, match="personal data"):
        add_case(path, json.dumps(private))


def test_the_committed_set_is_valid() -> None:
    load_golden(ROOT / "eval/regressions.jsonl")
