"""The permanent test set of confirmed mistakes, and the gate that keeps them fixed.

CI has neither the law nor the models, so it cannot answer questions itself. Instead the answers
are checked on a machine that has them, and the outcome is committed with a fingerprint of the
code it was made with. CI fails if a case that once passed fails now, or if the answering code
changed after the last run. These cases never count in headline metrics.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from kaghaz.core.config import Settings
from kaghaz.privacy.pii import mask_identifiers
from kaghaz_eval.answer_run import AnswerResult, find_problem
from kaghaz_eval.schemas import GoldenCase, load_golden

_SOURCE = Path("api/src/kaghaz")
# Everything that can change an answer.
WATCHED = ("agent", "rag", "prompts", "llm", "ml", "ingest", "privacy")
_SETTINGS = (
    "llm_provider",
    "llm_model",
    "llm_context_tokens",
    "embedding_model",
    "reranker_model",
    "rerank_candidates",
    "answer_sources",
    "answer_min_score",
    "agent_max_steps",
    "agent_max_cost_usd",
)


class CaseOutcome(BaseModel):
    """How one confirmed mistake did in the last run."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    passed: bool
    ever_passed: bool
    problem: str | None = None


class RegressionResults(BaseModel):
    """The committed outcome of the last run."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    run_at: datetime | None = None
    fingerprint: str = ""
    config: dict[str, object] = {}
    cases: dict[str, CaseOutcome] = {}


def read_results(path: Path) -> RegressionResults:
    """The saved outcome; empty if there has been no run."""
    if not path.exists():
        return RegressionResults()
    return RegressionResults.model_validate_json(path.read_bytes())


def code_fingerprint(root: Path, *, watched: Sequence[str] = WATCHED) -> str:
    """A hash of the code, prompts and default settings that decide an answer.

    Args:
        root: Repository root.
        watched: Folders of the API to include.
    """
    digest = sha256()
    files = [
        path
        for folder in watched
        for path in (root / _SOURCE / folder).rglob("*")
        if path.suffix in {".py", ".md"}
    ]
    if not files:
        raise FileNotFoundError(f"no source files under {root / _SOURCE}: run from the repo root")
    for path in sorted(files, key=lambda p: p.relative_to(root).as_posix()):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))  # same on Windows and Linux
    for name in _SETTINGS:
        digest.update(f"{name}={Settings.model_fields[name].default}".encode())
    return digest.hexdigest()


def combine(
    before: RegressionResults,
    results: Sequence[AnswerResult],
    *,
    fingerprint: str,
    config: dict[str, object],
) -> RegressionResults:
    """The new outcome. A case that ever passed stays marked, so it can never slip back."""
    cases = {}
    for result in results:
        problem = _problem(result)
        old = before.cases.get(result.case.id)
        cases[result.case.id] = CaseOutcome(
            passed=problem is None,
            ever_passed=problem is None or (old is not None and old.ever_passed),
            problem=problem,
        )
    return RegressionResults(
        run_at=datetime.now(UTC), fingerprint=fingerprint, config=config, cases=cases
    )


def _problem(result: AnswerResult) -> str | None:
    used, right = result.answer.tax_year.value, result.case.tax_year
    if right is not None and right not in {used, *result.other_years}:
        return f"used tax year {used} instead of {right}"
    if result.score.language_right is False:
        return "answered in another language"
    return find_problem(result)


def gate_problems(
    cases: Sequence[GoldenCase], results: RegressionResults, *, fingerprint: str
) -> list[str]:
    """Why the build must fail; empty when all is well."""
    if not cases and not results.cases:
        return []
    known = {case.id for case in cases}
    problems = [
        f"{case_id}: no result yet, run `kaghaz-eval regressions`"
        for case_id in sorted(known - results.cases.keys())
    ]
    problems += [
        f"{case_id}: was removed from the test set"
        for case_id in sorted(results.cases.keys() - known)
    ]
    problems += [
        f"{case_id}: a fixed mistake is back ({outcome.problem})"
        for case_id, outcome in results.cases.items()
        if outcome.ever_passed and not outcome.passed
    ]
    if results.fingerprint != fingerprint:
        problems.append("the answering code changed: run `kaghaz-eval regressions` again")
    return problems


def add_case(path: Path, text: str) -> GoldenCase:
    """Check one test case and append it to the set.

    Raises:
        ValueError: It is malformed, already there, or still holds an identifier.
    """
    case = GoldenCase.model_validate_json(text)
    line = case.model_dump_json(exclude_none=True)
    if any(mask_identifiers(t) != t for t in (case.question, *case.expected_answer)):
        raise ValueError(f"{case.id} still holds personal data")
    if path.exists() and any(old.id == case.id for old in load_golden(path)):
        raise ValueError(f"{case.id} is already in the test set")
    with path.open("a", encoding="utf-8", newline="\n") as file:
        file.write(line + "\n")
    return case
