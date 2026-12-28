"""The scores of the golden set as a committed file, and the gate that compares them.

CI has neither the law nor the models. The scores are measured on a machine that has them and are
committed with a fingerprint of the answering code and of the questions. CI fails if either has
changed since, or if a score fell by more than ``MAX_DROP`` compared with ``main``.
"""

import subprocess
from collections.abc import Sequence
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from kaghaz_eval.regressions import WATCHED, code_fingerprint
from kaghaz_eval.schemas import GoldenCase

MAX_DROP = 0.03
# The golden questions go to the Ask page; the agent has an evaluation of its own.
WATCHED_ANSWERS = tuple(folder for folder in WATCHED if folder != "agent")


class CaseScores(BaseModel):
    """What the gate needs to know about one golden question."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    recall_at_5: float | None  # None: should be refused, so nothing has to be found
    correctness: float  # 0 to 1; a question to refuse scores 1 if it was refused
    claims_kept: int
    claims_written: int


class GoldenResults(BaseModel):
    """The committed scores of the last full run."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    run_at: datetime
    fingerprint: str
    questions: str  # hash of the golden set
    reports: dict[str, str]
    cases: dict[str, CaseScores]


def read_golden_results(path: Path) -> GoldenResults | None:
    """The saved scores, or ``None`` if the file is missing or empty (no earlier version)."""
    if not path.exists() or not path.read_bytes().strip():
        return None
    return GoldenResults.model_validate_json(path.read_bytes())


def answers_fingerprint(root: Path) -> str:
    """A hash of the code, prompts and settings that decide an answer on the Ask page."""
    return code_fingerprint(root, watched=WATCHED_ANSWERS)


def questions_fingerprint(cases: Sequence[GoldenCase]) -> str:
    """A hash of the questions and expected answers. Marking one as reviewed changes nothing."""
    lines = sorted(case.model_dump_json(exclude={"reviewed", "tags"}) for case in cases)
    return sha256("\n".join(lines).encode()).hexdigest()


def headline(cases: Sequence[CaseScores]) -> dict[str, float]:
    """The three gated scores, from 0 to 1."""
    recalls = [case.recall_at_5 for case in cases if case.recall_at_5 is not None]
    written = sum(case.claims_written for case in cases)
    scores = {}
    if recalls:
        scores["recall@5"] = sum(recalls) / len(recalls)
    if cases:
        scores["correctness"] = sum(case.correctness for case in cases) / len(cases)
    if written:
        scores["citation precision"] = sum(case.claims_kept for case in cases) / written
    return scores


def golden_problems(
    now: GoldenResults | None, main: GoldenResults | None, *, fingerprint: str, questions: str
) -> list[str]:
    """Why the build must fail; empty when all is well.

    Only questions that both versions have are compared, so adding hard ones or dropping them
    cannot move a score.

    Args:
        now: The scores in this version.
        main: The scores on ``main``; ``None`` if it has none yet.
        fingerprint: Of the answering code in this version.
        questions: Of the golden set in this version.
    """
    if now is None:
        return ["there are no golden scores: run `kaghaz-eval full`"]
    problems = []
    if now.fingerprint != fingerprint:
        problems.append("the answering code changed: run `kaghaz-eval full` again")
    if now.questions != questions:
        problems.append("the golden questions changed: run `kaghaz-eval full` again")
    if main is None:
        return problems
    shared = sorted(now.cases.keys() & main.cases.keys())
    before = headline([main.cases[case_id] for case_id in shared])
    after = headline([now.cases[case_id] for case_id in shared])
    for name, old in before.items():
        new = after.get(name, 0.0)
        if old - new > MAX_DROP + 1e-9:  # exactly three points is still allowed
            problems.append(f"{name} fell from {old:.1%} to {new:.1%} on {len(shared)} questions")
    return problems


def changed_since(commit: str, root: Path) -> bool:
    """Whether the answering code differs from a commit that a report names."""
    folders = [f"api/src/kaghaz/{folder}" for folder in WATCHED_ANSWERS]
    done = subprocess.run(  # noqa: S603  # fixed program, the commit comes from our own report
        ["git", "diff", "--quiet", commit, "--", *folders, "api/src/kaghaz/core/config.py"],  # noqa: S607
        cwd=root,
        check=False,
        capture_output=True,
    )
    return done.returncode != 0
