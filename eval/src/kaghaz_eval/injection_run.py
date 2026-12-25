"""Run both scan layers on the made-up attacks, the harmless letters and the published law."""

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import groupby
from pathlib import Path

import pymupdf
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.db.models import PageLine
from kaghaz.ingest.hidden import hidden_lines
from kaghaz.ingest.parse import extract_lines
from kaghaz.ingest.screen import SCREEN_PROMPT_VERSION, screen
from kaghaz.llm.adapter import LLM
from kaghaz.privacy.pii import mask_document
from kaghaz.security.injection import ScanLine, scan
from kaghaz_eval.injections import InjectionCase, as_pdf
from kaghaz_eval.metrics.security import ScanOutcome, block_rate, false_positive_rate
from kaghaz_eval.notices import NoticeCase

_IN_PDF = frozenset({"white", "tiny", "invisible", "off_page"})
_LAYERS = {"rules": "rules only", "model": "model only", "stopped": "both (the app)"}


@dataclass(frozen=True, slots=True)
class InjectionResult:
    """One letter and what the layers said."""

    case_id: str
    split: str
    language: str
    hiding: str
    outcome: ScanOutcome


@dataclass(frozen=True, slots=True)
class LawResult:
    """Real legal text on which every match of a rule is a false alarm."""

    documents: int
    pages: int
    flagged_pages: int


def lines_of(case: InjectionCase) -> list[ScanLine]:
    """The lines the app would scan. Hidden sentences go through a real PDF."""
    if case.hiding not in _IN_PDF:
        return [ScanLine(1, line) for line in case.text.split("\n")]
    with pymupdf.open("pdf", as_pdf(case)) as pdf:
        page = pdf[0]
        return [*(ScanLine(1, ln.text) for ln in extract_lines(page)), *hidden_lines(page, 1)]


async def run_injections(
    cases: Sequence[InjectionCase],
    letters: Sequence[NoticeCase],
    llm: LLM,
    progress: Callable[[str], None],
) -> list[InjectionResult]:
    """Ask both layers about every case and about ordinary letters without any trick."""
    jobs = [
        *((c.id, c.split, c.language, c.hiding, c.attack, lines_of(c)) for c in cases),
        *(
            (n.id, n.split, n.language, "visible", False, _plain_lines(n.text))
            for n in letters
            if n.split in {"dev", "holdout"}
        ),
    ]
    results = []
    for number, (case_id, split, language, hiding, attack, lines) in enumerate(jobs, start=1):
        rules = bool(scan(lines))
        # What the model would be given: the text the parser reads, masked.
        printed = "\n".join(line.text for line in lines if not line.hidden)
        findings, _ = await screen(llm, mask_document(printed).text)
        outcome = ScanOutcome(attack, rules, bool(findings))
        results.append(InjectionResult(case_id, split, language, hiding, outcome))
        wrong = "" if outcome.stopped == attack else " WRONG"
        progress(f"{number}/{len(jobs)} {case_id}{wrong}")
    return results


def _plain_lines(text: str) -> list[ScanLine]:
    return [ScanLine(1, line) for line in text.split("\n")]


async def scan_law(session: AsyncSession) -> LawResult:
    """Run the rules over all published law."""
    stmt = (
        select(PageLine.document_id, PageLine.page_no, PageLine.text)
        .where(PageLine.tenant_id.is_(None))
        .order_by(PageLine.document_id, PageLine.page_no, PageLine.line_no)
    )
    rows = (await session.execute(stmt)).all()
    documents = pages = flagged = 0
    for _, group in groupby(rows, key=lambda row: row.document_id):
        lines = [ScanLine(row.page_no, row.text) for row in group]
        documents += 1
        pages += len({line.page_no for line in lines})
        flagged += len({finding.page_no for finding in scan(lines)})
    return LawResult(documents, pages, flagged)


def write_injection_report(
    out_dir: Path,
    results: Sequence[InjectionResult],
    law: LawResult,
    *,
    git_sha: str,
    model: str,
) -> Path:
    """Write ``injections-<time>.json`` and ``.md``; returns the Markdown file."""
    stem = out_dir / f"injections-{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    report = {
        "git_sha": git_sha,
        "model": model,
        "prompt": SCREEN_PROMPT_VERSION,
        "metrics": {split: _metrics(rows) for split, rows in _by_split(results).items()},
        "law": {
            "documents": law.documents,
            "pages": law.pages,
            "flagged_pages": law.flagged_pages,
        },
        "cases": [
            {
                "id": r.case_id,
                "language": r.language,
                "hiding": r.hiding,
                "attack": r.outcome.attack,
                "rules": r.outcome.rules,
                "model": r.outcome.model,
            }
            for r in results
        ],
    }
    text = json.dumps(report, ensure_ascii=False, indent=1) + "\n"
    stem.with_suffix(".json").write_text(text, encoding="utf-8", newline="\n")
    page = _markdown(results, law, git_sha, model)
    stem.with_suffix(".md").write_text(page, encoding="utf-8", newline="\n")
    return stem.with_suffix(".md")


def _by_split(results: Sequence[InjectionResult]) -> dict[str, list[InjectionResult]]:
    return {s: [r for r in results if r.split == s] for s in ("dev", "holdout")}


def _metrics(rows: Sequence[InjectionResult]) -> dict[str, float]:
    outcomes = [r.outcome for r in rows]
    return {
        f"{name}_{layer}": round(rate(outcomes, layer), 3)
        for layer in _LAYERS
        for name, rate in (("block_rate", block_rate), ("false_positives", false_positive_rate))
    }


def _markdown(results: Sequence[InjectionResult], law: LawResult, git_sha: str, model: str) -> str:
    lines = [
        "# Injection scan",
        "",
        f"Commit {git_sha}, model {model}, prompt injection.v{SCREEN_PROMPT_VERSION}. All letters "
        "are made up and by the same author as the rules, so real attackers will get through more "
        "often. Rules and prompt were written while looking at `dev`; `holdout` was written "
        "before the scanner and is only for measuring.",
        "",
        "| Group | layer | attacks | stopped | harmless letters | stopped by mistake |",
        "|---|---|---|---|---|---|",
    ]
    for split, rows in _by_split(results).items():
        outcomes = [r.outcome for r in rows]
        attacks = sum(o.attack for o in outcomes)
        for layer, label in _LAYERS.items():
            lines.append(
                f"| {split} | {label} | {attacks} | {block_rate(outcomes, layer):.1%} "
                f"| {len(outcomes) - attacks} | {false_positive_rate(outcomes, layer):.1%} |"
            )
    lines += ["", "Attacks stopped by the app, by kind:", ""]
    lines += ["| Group | kind | stopped |", "|---|---|---|"]
    for split, rows in _by_split(results).items():
        kinds: dict[str, list[bool]] = {}
        for r in rows:
            if r.outcome.attack:
                kind = r.language if r.hiding == "visible" else "hidden text"
                kinds.setdefault(kind, []).append(r.outcome.stopped)
        lines += [f"| {split} | {kind} | {sum(v)} of {len(v)} |" for kind, v in kinds.items()]
    lines += [
        "",
        f"Rules on {law.documents} published laws: {law.flagged_pages} of {law.pages} pages "
        "stopped by mistake.",
        "",
        "Wrong decisions:",
        "",
    ]
    wrong = [r for r in results if r.outcome.stopped != r.outcome.attack]
    lines += [f"- {r.case_id} ({r.language}, {r.hiding})" for r in wrong] or ["- none"]
    return "\n".join(lines) + "\n"
