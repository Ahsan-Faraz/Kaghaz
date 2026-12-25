"""Are judgments found by question and section, and are a case's facts read correctly?"""

import json
import statistics
import time
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.db.models import Document, Judgment
from kaghaz.ingest.case_facts import CaseFacts
from kaghaz.ingest.embed import load_lines
from kaghaz.ingest.judgments import facts_in
from kaghaz.ml.embedder import Embedder
from kaghaz.modules.judgments.service import base_section
from kaghaz.rag.judgments import CaseFilter, list_cases, search_cases
from kaghaz_eval.schemas import Language

_NOT_LOADED = (11, 26)  # numbers in data/SOURCES.md that the manifest leaves out
_TOP = 5
_FACTS = ("court", "case_no", "decided_on")


class JudgmentCase(BaseModel):
    """A question or a section number, and the cases that are right answers."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z0-9-]+$")
    kind: Literal["question", "section"]
    language: Language
    text: str = Field(min_length=1)
    cases: list[str] = Field(min_length=1)  # case numbers


@dataclass(frozen=True, slots=True)
class Found:
    """The case numbers a search returned, best first."""

    case: JudgmentCase
    numbers: list[str]
    seconds: float

    @property
    def rank(self) -> int | None:
        """Place of the first right case, from 1."""
        places = [n for n, number in enumerate(self.numbers, 1) if number in self.case.cases]
        return places[0] if places else None


@dataclass(frozen=True, slots=True)
class FactsRead:
    """What the rules read from one judgment, against what a person read."""

    case_no: str
    split: str  # the rules were written while looking at `tuning`
    right: dict[str, bool]
    blank: dict[str, bool]
    topics_right: int
    topics_given: int
    topics_wanted: int


def load_judgment_cases(path: Path) -> list[JudgmentCase]:
    """Read and validate the cases."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [JudgmentCase.model_validate_json(line) for line in lines if line.strip()]


async def run_searches(
    session: AsyncSession, embedder: Embedder, cases: Sequence[JudgmentCase]
) -> list[Found]:
    """Search as the website does: by question, or by section with no question."""
    results = []
    for case in cases:
        started = time.monotonic()
        if case.kind == "question":
            hits = await search_cases(session, case.text, embedder, CaseFilter(), limit=10)
        else:
            chosen = CaseFilter(section=base_section(case.text))
            hits = await list_cases(session, chosen, limit=50)
        numbers = [hit.judgment.case_no or "" for hit in hits]
        results.append(Found(case, numbers, time.monotonic() - started))
    return results


def load_labels(manifest: Path) -> list[dict[str, Any]]:
    """The hand-made list of facts, in the order of data/SOURCES.md."""
    entries: list[dict[str, Any]] = tomllib.loads(manifest.read_text(encoding="utf-8"))["judgment"]
    return entries


async def run_facts(
    session: AsyncSession, entries: Sequence[dict[str, Any]], *, today: date
) -> list[FactsRead]:
    """Read every published judgment by rule and compare with the hand-made list."""
    numbers = [n for n in range(1, len(entries) + 1 + len(_NOT_LOADED)) if n not in _NOT_LOADED]
    results = []
    for number, entry in zip(numbers, entries, strict=True):
        stmt = (
            select(Document, Judgment)
            .join(Judgment, Judgment.document_id == Document.id)
            .where(Document.source_url == entry["source_url"], Document.tenant_id.is_(None))
        )
        document, judgment = (await session.execute(stmt)).one()
        lines = await load_lines(session, document.id)
        facts = facts_in(lines, judgment.pages, today=today)
        results.append(_compare(entry, facts, "tuning" if number % 2 else "holdout"))
    return results


def _compare(entry: dict[str, Any], facts: CaseFacts, split: str) -> FactsRead:
    read = {name: getattr(facts, name) for name in _FACTS}
    topics = set(entry["topics"])
    return FactsRead(
        str(entry["case_no"]),
        split,
        {name: read[name] == entry.get(name) for name in _FACTS},
        {name: read[name] is None and entry.get(name) is not None for name in _FACTS},
        len(topics & {t.value for t in facts.topics}),
        len(facts.topics),
        len(topics),
    )


def write_judgment_report(
    out_dir: Path,
    found: Sequence[Found],
    facts: Sequence[FactsRead],
    *,
    git_sha: str,
    model: str,
) -> Path:
    """Write ``judgments-<time>.json`` and ``.md``; returns the Markdown file."""
    questions = [f for f in found if f.case.kind == "question"]
    sections = [f for f in found if f.case.kind == "section"]
    metrics = {
        "questions": {
            language: _ranks([f for f in questions if language in (f.case.language, "all")])
            for language in ("all", "en", "roman_ur", "ur")
        },
        "sections": {
            "wanted": sum(len(f.case.cases) for f in sections),
            "found": sum(len(set(f.case.cases) & set(f.numbers)) for f in sections),
        },
        "median_seconds": round(statistics.median(f.seconds for f in questions), 2),
        "facts": {
            split: _fact_counts([f for f in facts if f.split == split])
            for split in ("tuning", "holdout")
        },
    }
    report = {
        "git_sha": git_sha,
        "embedding_model": model,
        "metrics": metrics,
        "cases": [
            {"id": f.case.id, "text": f.case.text, "rank": f.rank, "found": f.numbers[:10]}
            for f in found
        ],
    }
    stem = out_dir / f"judgments-{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    text = json.dumps(report, ensure_ascii=False, indent=1) + "\n"
    stem.with_suffix(".json").write_text(text, encoding="utf-8", newline="\n")
    page = stem.with_suffix(".md")
    lines = _page(metrics, found, facts, git_sha=git_sha, model=model)
    page.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return page


def _ranks(found: Sequence[Found]) -> dict[str, float]:
    ranks = [f.rank for f in found]
    return {
        "questions": len(ranks),
        "first": sum(r == 1 for r in ranks),
        "top_5": sum(r is not None and r <= _TOP for r in ranks),
        "mrr": round(sum(1 / r for r in ranks if r) / max(len(ranks), 1), 3),
    }


def _fact_counts(facts: Sequence[FactsRead]) -> dict[str, int]:
    counts = {"judgments": len(facts)}
    for name in _FACTS:
        counts[name] = sum(f.right[name] for f in facts)
        counts[f"{name}_blank"] = sum(f.blank[name] for f in facts)
    counts["topics_right"] = sum(f.topics_right for f in facts)
    counts["topics_given"] = sum(f.topics_given for f in facts)
    counts["topics_wanted"] = sum(f.topics_wanted for f in facts)
    return counts


def _page(
    metrics: dict[str, object],
    found: Sequence[Found],
    facts: Sequence[FactsRead],
    *,
    git_sha: str,
    model: str,
) -> list[str]:
    numbers = json.loads(json.dumps(metrics))
    lines = [
        "# Judgment library",
        "",
        f"Commit {git_sha}, search model {model}, {len(facts)} published judgments. The questions "
        "and their right cases were written before the first search was run, by the same author "
        "as the feature. Not checked by a lawyer.",
        "",
        "## Found by question",
        "",
        "| Language | questions | a right case first | a right case in the first 5 | MRR |",
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| {language} | {m['questions']} | {m['first']} | {m['top_5']} | {m['mrr']} |"
        for language, m in numbers["questions"].items()
    ]
    s = numbers["sections"]
    lines += [
        "",
        f"Median time per question: {numbers['median_seconds']} s.",
        "",
        "## Found by section",
        "",
        f"{s['found']} of {s['wanted']} cases that turn on a section are listed for it.",
        "",
        "## Facts read by rule",
        "",
        "Used for a firm's own files; published judgments use the hand-made list. The rules were "
        "written while looking at `tuning`. `holdout` is weaker proof than it sounds: the first "
        "and last pages of all files had been read before.",
        "",
        "| Group | judgments | court | case number | date (left blank) | topics right / given / "
        "wanted |",
        "|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {split} | {c['judgments']} | {c['court']} | {c['case_no']} |"
        f" {c['decided_on']} ({c['decided_on_blank']}) |"
        f" {c['topics_right']} / {c['topics_given']} / {c['topics_wanted']} |"
        for split, c in numbers["facts"].items()
    ]
    missed = [f for f in found if (_short(f) if f.case.kind == "section" else not _near_top(f))]
    lines += ["", "Missed:", ""]
    lines += [f"- {f.case.id} ({f.case.text}): {_miss(f)}" for f in missed] or ["- none"]
    return lines


def _near_top(found: Found) -> bool:
    return found.rank is not None and found.rank <= _TOP


def _short(found: Found) -> bool:
    """A section list that lacks one of its cases."""
    return not set(found.case.cases) <= set(found.numbers)


def _miss(found: Found) -> str:
    if found.case.kind == "question":
        return f"first right case at {found.rank or 'none of the first 10'}"
    return "not listed: " + ", ".join(sorted(set(found.case.cases) - set(found.numbers)))
