from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

from kaghaz_eval.golden_gate import (
    WATCHED_ANSWERS,
    CaseScores,
    GoldenResults,
    answers_fingerprint,
    changed_since,
    golden_problems,
    headline,
    questions_fingerprint,
    read_golden_results,
)
from kaghaz_eval.regressions import code_fingerprint
from kaghaz_eval.run_eval import app
from kaghaz_eval.schemas import load_golden

pytestmark = pytest.mark.unit
ROOT = Path(__file__).parents[2]
GOOD = CaseScores(recall_at_5=1, correctness=1, claims_kept=1, claims_written=1)
BAD = CaseScores(recall_at_5=0, correctness=0, claims_kept=0, claims_written=1)


def _results(good: int, bad: int = 0, *, code: str = "c", first: int = 0) -> GoldenResults:
    scores = [GOOD] * good + [BAD] * bad
    cases = {f"q{first + n}": score for n, score in enumerate(scores)}
    return GoldenResults(
        run_at=datetime.now(UTC), fingerprint=code, questions="q", reports={}, cases=cases
    )


def _problems(now: GoldenResults | None, main: GoldenResults | None) -> list[str]:
    return golden_problems(now, main, fingerprint="c", questions="q")


def test_a_drop_of_more_than_three_points_fails_for_each_score() -> None:
    problems = _problems(_results(96, 4), _results(100))

    assert [p.split(" fell")[0] for p in problems] == [
        "recall@5",
        "correctness",
        "citation precision",
    ]
    assert "from 100.0% to 96.0% on 100 questions" in problems[0]


def test_a_drop_of_three_points_or_a_gain_passes() -> None:
    assert _problems(_results(97, 3), _results(100)) == []
    assert _problems(_results(100), _results(50, 50)) == []


def test_only_shared_questions_are_compared() -> None:
    harder = _results(100).cases | _results(0, 50, first=100).cases

    assert _problems(_results(100).model_copy(update={"cases": harder}), _results(100)) == []


def test_removing_easy_questions_does_not_hide_a_drop() -> None:
    now = _results(100, 0).model_copy(update={"cases": _results(8, 2).cases})

    assert "correctness fell" in " ".join(_problems(now, _results(100)))


def test_scores_made_with_other_code_or_questions_fail() -> None:
    stale = _results(5, code="old")

    assert "code changed" in _problems(stale, None)[0]
    changed = golden_problems(_results(5), None, fingerprint="c", questions="new")
    assert "questions changed" in changed[0]
    assert "no golden scores" in _problems(None, _results(5))[0]


def test_answering_a_question_that_should_be_refused_lowers_correctness() -> None:
    refused = CaseScores(recall_at_5=None, correctness=1, claims_kept=0, claims_written=0)
    answered = refused.model_copy(update={"correctness": 0})

    assert headline([refused, answered]) == {"correctness": 0.5}


def test_no_earlier_scores_is_not_an_error(tmp_path: Path) -> None:
    empty = tmp_path / "main.json"
    empty.write_text("", encoding="utf-8")

    assert read_golden_results(empty) is None
    assert read_golden_results(tmp_path / "missing.json") is None


def test_agent_code_does_not_make_the_answer_scores_stale() -> None:
    assert "agent" not in WATCHED_ANSWERS
    assert answers_fingerprint(ROOT) != code_fingerprint(ROOT)


def test_marking_a_question_as_reviewed_keeps_the_scores_valid() -> None:
    cases = load_golden(ROOT / "eval/golden.jsonl")
    reviewed = [case.model_copy(update={"reviewed": True}) for case in cases]
    reworded = [cases[0].model_copy(update={"question": "Another question?"}), *cases[1:]]

    assert questions_fingerprint(reviewed) == questions_fingerprint(cases)
    assert questions_fingerprint(reworded) != questions_fingerprint(cases)


def test_an_unknown_commit_counts_as_changed() -> None:
    assert changed_since("0000000", ROOT)


def test_the_golden_set_has_the_size_and_mix_of_the_plan() -> None:
    cases = load_golden(ROOT / "eval/golden.jsonl")
    languages = [case.language for case in cases]

    assert len(cases) >= 100
    assert languages.count("en") >= 50
    assert languages.count("roman_ur") >= 30
    assert languages.count("ur") >= 20
    assert sum(case.should_refuse for case in cases) >= 15


@pytest.mark.parametrize(("bad", "code"), [(0, 0), (40, 1)])
def test_the_command_fails_the_build_when_a_score_fell(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad: int, code: int
) -> None:
    monkeypatch.chdir(ROOT)
    golden = load_golden(ROOT / "eval/golden.jsonl")
    now = _results(100 - bad, bad).model_copy(
        update={
            "fingerprint": answers_fingerprint(Path()),
            "questions": questions_fingerprint(golden),
        }
    )
    (tmp_path / "now.json").write_text(now.model_dump_json(), encoding="utf-8")
    (tmp_path / "main.json").write_text(_results(100).model_dump_json(), encoding="utf-8")
    monkeypatch.setattr("kaghaz_eval.run_eval._GOLDEN_RESULTS", tmp_path / "now.json")

    done = CliRunner().invoke(app, ["gate", "--main-scores", str(tmp_path / "main.json")])

    assert done.exit_code == code
    assert ("compared with main" in done.output) is (code == 0)
