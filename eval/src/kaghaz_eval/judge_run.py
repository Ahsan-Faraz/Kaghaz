"""Judge a saved answer report, and turn the three reports of a full run into golden scores."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean
from typing import Any

from kaghaz.llm.adapter import LLM
from kaghaz_eval.golden_gate import (
    CaseScores,
    GoldenResults,
    answers_fingerprint,
    headline,
    questions_fingerprint,
)
from kaghaz_eval.metrics.faithfulness import Metric, score_faithfulness
from kaghaz_eval.metrics.judge import Label, agreement, judge_answer
from kaghaz_eval.metrics.retrieval import recall_at
from kaghaz_eval.schemas import GoldenCase

LATER_BATCH = "batch-2"  # tag of the questions written after the answering code

type Report = dict[str, Any]  # reason: a report file, checked where it is read


@dataclass(frozen=True, slots=True)
class JudgedCase:
    """The opinion on one answer. Refused questions are not judged."""

    id: str
    language: str
    correctness: float | None
    faithfulness: float | None


async def check_judge(llm: LLM, labels: Sequence[Label]) -> dict[str, int]:
    """Compare the judge with the answers that were scored by hand."""
    pairs = [
        (await judge_answer(llm, one.question, one.expected, one.answer), one.label / 2)
        for one in labels
    ]
    return agreement(pairs)


async def judge_case(
    llm: LLM,
    faithfulness: Metric | None,
    case: GoldenCase,
    saved: Report,
    passages: Sequence[str],
) -> JudgedCase:
    """Judge one saved answer.

    Args:
        llm: The judging model.
        faithfulness: The metric from ``load_faithfulness``, or ``None``.
        case: The golden question.
        saved: Its entry in the answer report.
        passages: The sources the answer was written from, in the order it cites them.
    """
    claims = saved["claims"]
    answer = " ".join(claim["text"] for claim in claims)
    if not answer:
        return JudgedCase(case.id, case.language, None, None)
    right = None
    if not case.should_refuse:
        right = await judge_answer(llm, case.question, case.expected_answer, answer)
    faithful = None
    if faithfulness is not None:
        cited = sorted({n for claim in claims for n in claim["citations"]})
        texts = [passages[n - 1] for n in cited]
        faithful = await score_faithfulness(faithfulness, case.question, answer, texts)
    return JudgedCase(case.id, case.language, right, faithful)


def golden_results(
    cases: Sequence[GoldenCase],
    reports: Mapping[str, tuple[Path, Report]],
    judged: Mapping[str, JudgedCase],
    *,
    strategy: str,
    root: Path,
) -> GoldenResults:
    """Combine a retrieval report, an answer report and the judge's opinions.

    Raises:
        ValueError: A golden question is missing from a report.
    """
    ranks = {c["id"]: c["ranks"] for c in reports["retrieval"][1]["cases"][strategy]}
    saved = {c["id"]: c for c in reports["answers"][1]["cases"]}
    scores = {}
    for case in cases:
        if case.id not in saved or not (case.should_refuse or case.id in ranks):
            raise ValueError(f"{case.id} is not in the reports: run them on the whole golden set")
        answer = saved[case.id]
        refused = answer["refusal"] is not None and not answer.get("failed")
        opinion = judged[case.id].correctness
        kept = len(answer["claims"])
        scores[case.id] = CaseScores(
            recall_at_5=None if case.should_refuse else recall_at(ranks[case.id], 5),
            correctness=float(refused) if case.should_refuse else opinion or 0.0,
            claims_kept=kept,
            claims_written=kept + len(answer["removed"]),
        )
    return GoldenResults(
        run_at=datetime.now(UTC),
        fingerprint=answers_fingerprint(root),
        questions=questions_fingerprint(cases),
        reports={name: path.name for name, (path, _) in reports.items()},
        cases=scores,
    )


def write_judge_report(
    out_dir: Path,
    cases: Sequence[GoldenCase],
    judged: Sequence[JudgedCase],
    trust: Mapping[str, int],
    results: GoldenResults,
    *,
    config: Mapping[str, object],
) -> Path:
    """Write ``golden-<time>.json`` and ``.md``; returns the Markdown file."""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = out_dir / f"golden-{stamp}.md"
    payload = {
        "config": dict(config),
        "reports": results.reports,
        "scores": headline(list(results.cases.values())),
        "judge_against_hand_labels": dict(trust),
        "cases": [asdict(j) for j in judged],
    }
    path.with_suffix(".json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    path.write_text(
        _markdown(cases, judged, trust, results, config=config, stamp=stamp), encoding="utf-8"
    )
    return path


def _markdown(
    cases: Sequence[GoldenCase],
    judged: Sequence[JudgedCase],
    trust: Mapping[str, int],
    results: GoldenResults,
    *,
    config: Mapping[str, object],
    stamp: str,
) -> str:
    groups = {"All": list(cases)} | {
        name: [c for c in cases if c.language == name] for name in ("en", "ur", "roman_ur")
    }
    groups["First batch"] = [c for c in cases if LATER_BATCH not in c.tags]
    groups["Second batch"] = [c for c in cases if LATER_BATCH in c.tags]
    opinions = {j.id: j for j in judged}
    columns = [_column(group, opinions, results) for group in groups.values()]
    n = trust["answers"]
    lines = [
        f"# Golden set {stamp}",
        "",
        f"**Status: UNREVIEWED** ({sum(c.reviewed for c in cases)} of {len(cases)} cases checked "
        "by a tax professional).",
        "",
        *(f"- {key}: {value}" for key, value in config.items()),
        *(f"- {name} report: {file}" for name, file in results.reports.items()),
        "",
        "| Score | " + " | ".join(groups) + " |",
        "|---" * (len(groups) + 1) + "|",
        *(
            f"| {name} | " + " | ".join(column[name] for column in columns) + " |"
            for name in columns[0]
        ),
        "",
        "The first batch was used while building Kaghaz. The second was written on 29 December "
        "2026; compare it with the first to see how Kaghaz does on questions it was not tuned on.",
        "",
        "Correctness counts a refused question that has an answer as 0. The gate counts a "
        "question that should be refused too: 1 if it was, 0 if not.",
        "",
        "## Can the judge be trusted?",
        "",
        f"Compared with {n} answers labelled by hand before the judge saw them. "
        "They were labelled by the AI assistant that builds Kaghaz, not by a tax professional.",
        "",
        f"- Same score (0, 1 or 2): {trust['same_score']} of {n}",
        f"- Agree whether the answer is fully right: {trust['agree_on_fully_right']} of {n}",
        f"- Called fully right by the judge, but not by hand: {trust['passed_wrongly']}",
        f"- Not called fully right by the judge, but by hand: {trust['failed_wrongly']}",
        "",
        "## Not fully right",
        "",
    ]
    for case in cases:
        score = results.cases[case.id].correctness
        if score < 1:
            lines.append(f"- `{case.id}` {score:.2f}")
    return "\n".join(lines) + "\n"


def _mean(values: Sequence[float]) -> str:
    return f"{mean(values):.3f}" if values else "-"


def _column(
    cases: Sequence[GoldenCase], opinions: Mapping[str, JudgedCase], results: GoldenResults
) -> dict[str, str]:
    scores = [results.cases[c.id] for c in cases]
    gated = headline(scores)
    answerable = [results.cases[c.id].correctness for c in cases if not c.should_refuse]
    answered = [
        o for c in cases if not c.should_refuse if (o := opinions[c.id]).correctness is not None
    ]
    refusals = [results.cases[c.id].correctness for c in cases if c.should_refuse]
    faithful = [f for c in cases if (f := opinions[c.id].faithfulness) is not None]
    return {
        "Questions": str(len(cases)),
        "recall@5": f"{gated.get('recall@5', 0):.3f}",
        "Correctness of questions with an answer (judge)": _mean(answerable),
        "... of those it did answer": _mean([o.correctness or 0 for o in answered]),
        "Fully right": f"{sum(s == 1 for s in answerable)} of {len(answerable)}",
        "Refused when it should": f"{sum(refusals):.0f} of {len(refusals)}",
        "Citation precision (claims that passed our checker)": (
            f"{gated.get('citation precision', 0):.3f}"
        ),
        "Faithfulness (RAGAS)": f"{mean(faithful):.3f} on {len(faithful)}" if faithful else "-",
        "Correctness as the gate counts it": f"{gated.get('correctness', 0):.3f}",
    }
