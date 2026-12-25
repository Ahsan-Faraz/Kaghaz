"""Mask and read the made-up notices, and write a report."""

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from kaghaz.llm.adapter import LLM
from kaghaz.modules.notices.extraction import PROMPT_VERSION, extract_fields
from kaghaz.modules.notices.schemas import NoticeFields
from kaghaz.privacy.names import NameModel
from kaghaz.privacy.pii import mask_document
from kaghaz_eval.metrics.extraction import FIELDS, score_fields
from kaghaz_eval.metrics.privacy import MaskingScore, precision, recall, score_masking
from kaghaz_eval.notices import NoticeCase

_GROUPS = ("dev", "holdout", "hard", "hard_holdout")
_MASKING_ONLY = frozenset({"hard", "hard_holdout"})  # their fields repeat dev and holdout
_IDENTIFIERS = frozenset({"CNIC", "NTN", "STRN", "PHONE", "EMAIL", "IBAN"})


@dataclass(frozen=True, slots=True)
class NoticeResult:
    """One notice: how well it was masked and read. ``fields`` is None for masking-only cases."""

    case: NoticeCase
    masking: MaskingScore
    fields: NoticeFields | None
    correct: dict[str, bool]
    seconds: float


async def read_notices(
    cases: Sequence[NoticeCase], llm: LLM, names: NameModel, progress: Callable[[str], None]
) -> list[NoticeResult]:
    """Mask every notice and read the fields of those that are not for masking only."""
    results: list[NoticeResult] = []
    for number, case in enumerate(cases, start=1):
        masked = mask_document(case.text, names)
        fields, correct, seconds = None, {}, 0.0
        if case.split not in _MASKING_ONLY:
            fields, usage = await extract_fields(llm, masked.text)
            correct, seconds = score_fields(case.expected, fields), usage.seconds
        results.append(NoticeResult(case, score_masking(case, masked), fields, correct, seconds))
        wrong = [field for field, right in correct.items() if not right]
        progress(f"{number}/{len(cases)} {case.id} {'wrong: ' + ', '.join(wrong) if wrong else ''}")
    return results


def write_notice_report(
    out_dir: Path, results: Sequence[NoticeResult], *, git_sha: str, model: str
) -> Path:
    """Write ``notices-<time>.json`` and ``.md``; returns the Markdown file."""
    groups = {g: [r for r in results if r.case.split == g] for g in _GROUPS}
    groups = {g: rows for g, rows in groups.items() if rows}
    stem = out_dir / f"notices-{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    report = {
        "git_sha": git_sha,
        "model": model,
        "prompt": PROMPT_VERSION,
        "masking": {g: _masking(rows) for g, rows in groups.items()},
        "extraction": {
            g: _extraction(rows) for g, rows in groups.items() if g not in _MASKING_ONLY
        },
        "cases": [
            {
                "id": r.case.id,
                "leaked": [f"{i.kind}: {i.value}" for i in r.masking.leaked],  # invented people
                "wrongly_masked": list(r.masking.wrongly_masked),
                "wrong_fields": [f for f, right in r.correct.items() if not right],
                "fields": r.fields.model_dump(mode="json") if r.fields else None,
                "seconds": round(r.seconds, 1),
            }
            for r in results
        ],
    }
    text = json.dumps(report, ensure_ascii=False, indent=1) + "\n"
    stem.with_suffix(".json").write_text(text, encoding="utf-8")
    stem.with_suffix(".md").write_text(_markdown(groups, git_sha, model), encoding="utf-8")
    return stem.with_suffix(".md")


def _masking(rows: Sequence[NoticeResult]) -> dict[str, float | int]:
    scores = [r.masking for r in rows]
    return {
        "notices": len(rows),
        "recall": round(recall(scores), 3),
        "recall_identifiers": round(recall(scores, _IDENTIFIERS), 3),
        "recall_names": round(recall(scores, frozenset({"NAME"})), 3),
        "recall_addresses": round(recall(scores, frozenset({"ADDRESS"})), 3),
        "precision": round(precision(scores), 3),
    }


def _extraction(rows: Sequence[NoticeResult]) -> dict[str, float]:
    by_field = {f: sum(r.correct[f] for r in rows) / len(rows) for f in FIELDS}
    whole = sum(all(r.correct.values()) for r in rows) / len(rows)
    average = sum(by_field.values()) / len(by_field)
    return {k: round(v, 3) for k, v in (by_field | {"average": average, "all": whole}).items()}


def _markdown(groups: dict[str, list[NoticeResult]], git_sha: str, model: str) -> str:
    lines = [
        "# Notices: masking and extraction",
        "",
        f"Commit {git_sha}, model {model}, prompt notice.v{PROMPT_VERSION}. All notices are made "
        "up, and the same author wrote the notices and the rules, so real notices will score "
        "lower. Rules and prompts were written while looking at `dev`; `holdout` uses other "
        "layouts and names. `hard` adds people and places named in running text, and was "
        "looked at too; `hard_holdout` does the same with new ones, for measuring only.",
        "",
        "| Masking | notices | recall | identifiers | names | addresses | precision |",
        "|---|---|---|---|---|---|---|",
    ]
    for group, rows in groups.items():
        count, *shares = _masking(rows).values()
        lines.append(f"| {group} | {count} | " + " | ".join(f"{s:.1%}" for s in shares) + " |")
    scored = {g: _extraction(rows) for g, rows in groups.items() if g not in _MASKING_ONLY}
    if scored:
        lines += ["", f"| Field | {' | '.join(scored)} |", "|---" * (len(scored) + 1) + "|"]
        for name in (*FIELDS, "average", "all"):
            label = "all fields right" if name == "all" else name
            lines.append(
                f"| {label} | " + " | ".join(f"{s[name]:.1%}" for s in scored.values()) + " |"
            )
        wrong = [r for rows in groups.values() for r in rows if not all(r.correct.values())]
        lines += ["", "Notices with a wrong field:", ""]
        lines += [
            f"- {r.case.id}: {', '.join(f for f, right in r.correct.items() if not right)}"
            for r in wrong
        ] or ["- none"]
    return "\n".join(lines) + "\n"
