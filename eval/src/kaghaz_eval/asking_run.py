"""Does Kaghaz ask for the right missing fact, and only when one is missing?"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.llm.adapter import LLM
from kaghaz.rag.facts import Fact, SalaryFacts, Topic, next_fact
from kaghaz.rag.salary import PROMPT_VERSION, read_facts
from kaghaz.rag.salary_law import find_salary_law
from kaghaz.rag.timefilter import choose_tax_year
from kaghaz_eval.schemas import GoldenCase, Language

SPLITS = ("dev", "holdout")
_GENERAL = "general"


class AskingCase(BaseModel):
    """A question, the facts it states and the fact that must be asked for next."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z0-9-]+$")
    split: Literal["dev", "holdout"]
    language: Language
    question: str = Field(min_length=5)
    topic: Topic | Literal["other"]  # other: must be answered like any question
    asks: Fact | None
    facts: dict[str, Decimal | bool | str]

    @model_validator(mode="after")
    def _other_asks_nothing(self) -> Self:
        if self.topic == "other" and (self.asks or self.facts):
            raise ValueError("a general question states no facts and asks for none")
        return self


@dataclass(frozen=True, slots=True)
class AskingResult:
    """What Kaghaz did with one question."""

    case_id: str
    group: str  # dev, holdout, or general for the questions of the other test sets
    language: str
    question: str
    expected: str
    got: str
    facts_right: bool

    @property
    def right(self) -> bool:
        """The right thing happened next, and every fact was read correctly."""
        return self.expected == self.got and self.facts_right


def load_asking(path: Path) -> list[AskingCase]:
    """Read and validate the cases."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [AskingCase.model_validate_json(line) for line in lines if line.strip()]


async def run_asking(
    session: AsyncSession,
    llm: LLM,
    cases: Sequence[AskingCase],
    general: Sequence[GoldenCase],
    *,
    today: date,
) -> list[AskingResult]:
    """Read every question once and note what would be asked next."""
    results = []
    for case in cases:
        got, facts = await _next_step(session, llm, case.question, today)
        expected = (
            "general answer" if case.topic == "other" else f"{case.topic}: {case.asks or 'answer'}"
        )
        results.append(
            AskingResult(
                case.id,
                case.split,
                case.language,
                case.question,
                expected,
                got,
                got == "general answer" or _facts_match(case, facts),
            )
        )
    for golden in general:
        got, _ = await _next_step(session, llm, golden.question, today)
        results.append(
            AskingResult(
                golden.id, _GENERAL, golden.language, golden.question, "general answer", got, True
            )
        )
    return results


async def _next_step(
    session: AsyncSession, llm: LLM, question: str, today: date
) -> tuple[str, SalaryFacts | None]:
    facts, _ = await read_facts(llm, question)
    if facts is None:
        return "general answer", None
    law = await find_salary_law(session, choose_tax_year(question, today=today).year)
    if law is None:
        return "general answer", facts
    return f"{facts.topic}: {next_fact(facts, law.tax_on) or 'answer'}", facts


def _facts_match(case: AskingCase, facts: SalaryFacts | None) -> bool:
    if facts is None:
        return not case.facts
    read = facts.model_dump(exclude_none=True, exclude={"topic"})
    about_allowance = {Topic.MEDICAL_ALLOWANCE_TAX, Topic.MEDICAL_EXEMPTION}
    if facts.topic in about_allowance and "medical_allowance" not in case.facts:
        read.pop("medical_allowance", None)  # implied by the topic
    return read == case.facts


def write_asking_report(
    out_dir: Path, results: Sequence[AskingResult], *, git_sha: str, model: str
) -> Path:
    """Write ``asking-<time>.json`` and ``.md``; returns the Markdown file."""
    stem = out_dir / f"asking-{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    counts = {group: _counts(results, group) for group in (*SPLITS, _GENERAL)}
    report = {
        "git_sha": git_sha,
        "model": model,
        "prompt": PROMPT_VERSION,
        "metrics": counts,
        "cases": [
            {"id": r.case_id, "expected": r.expected, "got": r.got, "right": r.right}
            for r in results
        ],
    }
    text = json.dumps(report, ensure_ascii=False, indent=1) + "\n"
    stem.with_suffix(".json").write_text(text, encoding="utf-8", newline="\n")
    lines = [
        "# Asking before answering",
        "",
        f"Commit {git_sha}, model {model}, prompt salary.v{PROMPT_VERSION}. Questions about the "
        "asker's own salary, with and without the facts the answer depends on. The prompt was "
        "written while looking at `dev`; `holdout` was written before the feature and is only for "
        "measuring. `general` is every question of the other test sets: none may be interrupted. "
        "Unreviewed.",
        "",
        "| Group | right next step | and every fact read right | general questions left alone |",
        "|---|---|---|---|",
    ]
    for group, c in counts.items():
        own = f"{c['step_right']} of {c['own']}" if c["own"] else "-"
        facts = f"{c['all_right']} of {c['own']}" if c["own"] else "-"
        lines.append(f"| {group} | {own} | {facts} | {c['left_alone']} of {c['general']} |")
    lines += ["", "Wrong:", ""]
    lines += [
        f"- {r.case_id}: expected {r.expected}, got {r.got}"
        + ("" if r.facts_right else " (a fact was misread)")
        for r in results
        if not r.right
    ] or ["- none"]
    page = stem.with_suffix(".md")
    page.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return page


def _counts(results: Sequence[AskingResult], group: str) -> dict[str, int]:
    rows = [r for r in results if r.group == group]
    own = [r for r in rows if r.expected != "general answer"]
    other = [r for r in rows if r.expected == "general answer"]
    return {
        "own": len(own),
        "step_right": sum(r.expected == r.got for r in own),
        "all_right": sum(r.right for r in own),
        "general": len(other),
        "left_alone": sum(r.right for r in other),
    }
