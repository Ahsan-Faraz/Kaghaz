import tomllib
from pathlib import Path

import pytest

from kaghaz_eval.judgment_run import Found, JudgmentCase, load_judgment_cases

pytestmark = pytest.mark.unit
ROOT = Path(__file__).parents[2]


def test_every_right_answer_is_a_published_judgment() -> None:
    manifest = tomllib.loads((ROOT / "data/judgments.toml").read_text(encoding="utf-8"))
    published = {entry["case_no"] for entry in manifest["judgment"]}
    wanted = {n for c in load_judgment_cases(ROOT / "eval/judgments.jsonl") for n in c.cases}

    assert wanted <= published


def test_rank_is_the_place_of_the_first_right_case() -> None:
    case = JudgmentCase(id="a", kind="question", language="en", text="x", cases=["B", "C"])

    assert Found(case, ["A", "C", "B"], 0.1).rank == 2
    assert Found(case, ["A"], 0.1).rank is None
