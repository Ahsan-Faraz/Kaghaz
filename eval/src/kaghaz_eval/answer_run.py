"""Run the whole answering pipeline on the golden set and report on the answers.

Searching and reranking are slow and do not depend on the prompts, so their results are kept in
``eval/.cache`` (never committed) and reused while only prompts or the language model change.
"""

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from statistics import median

from pydantic import BaseModel, ConfigDict, TypeAdapter
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.errors import UpstreamUnavailableError
from kaghaz.llm.adapter import LLM
from kaghaz.privacy.pii import mask_identifiers
from kaghaz.rag.hybrid import search_candidates
from kaghaz.rag.language import detect_language
from kaghaz.rag.pipeline import (
    AnswerOptions,
    Models,
    answer_from_sources,
    choose_sources,
    refuse,
)
from kaghaz.rag.rerank import rerank
from kaghaz.rag.rewrite import rewrite_question
from kaghaz.rag.schemas import (
    GroundedAnswer,
    RefusalReason,
    RetrievedChunk,
    SearchScope,
    SearchText,
)
from kaghaz.rag.timefilter import choose_tax_year
from kaghaz_eval.metrics.generation import AnswerScore, score_answer, share
from kaghaz_eval.retrieval_run import AS_OF
from kaghaz_eval.schemas import GoldenCase


@dataclass(frozen=True, slots=True)
class Ranked:
    """What was searched for a question, and every candidate, best first."""

    search: SearchText
    passages: list[RetrievedChunk]


_RANKED = TypeAdapter(Ranked)


@dataclass(frozen=True, slots=True)
class AnswerResult:
    """One case with its answer and score."""

    case: GoldenCase
    search: SearchText
    answer: GroundedAnswer
    score: AnswerScore
    other_years: frozenset[int] = frozenset()  # a task can read the law of several years
    failed: bool = False  # the model gave no usable reply; a user would have seen an error


class _Alive(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ok: bool


_RESULT = TypeAdapter(AnswerResult)


@dataclass(frozen=True, slots=True)
class Progress:
    """Finished answers on disk, so that a run that breaks off can go on where it stopped."""

    folder: Path
    version: str  # everything besides the question that decides an answer

    def _path(self, case: GoldenCase) -> Path:
        key = f"{self.version}{chr(0)}{case.model_dump_json()}"
        return self.folder / f"done-{sha256(key.encode()).hexdigest()[:24]}.json"

    def read(self, case: GoldenCase) -> AnswerResult | None:
        """The answer from the run that broke off, or ``None``."""
        path = self._path(case)
        return _RESULT.validate_json(path.read_bytes()) if path.exists() else None

    def write(self, result: AnswerResult) -> None:
        """Keep a finished answer."""
        self.folder.mkdir(parents=True, exist_ok=True)
        self._path(result.case).write_bytes(_RESULT.dump_json(result))

    def clear(self, cases: Sequence[GoldenCase]) -> None:
        """Forget a complete run, so that the next one measures again."""
        for case in cases:
            self._path(case).unlink(missing_ok=True)


@dataclass(frozen=True, slots=True)
class RankCache:
    """Reranked passages on disk, keyed by everything that could change them."""

    folder: Path
    embedding_model: str
    reranker_model: str
    candidates: int
    index_version: str
    rewriter: str  # model and prompt version that write the English question

    def path(self, question: str) -> Path:
        """File for a question."""
        parts = (
            question,
            self.embedding_model,
            self.reranker_model,
            str(self.candidates),
            self.index_version,
            self.rewriter,
        )
        return self.folder / f"{sha256(chr(0).join(parts).encode()).hexdigest()[:24]}.json"

    def read(self, question: str) -> Ranked | None:
        """The saved search, or ``None``."""
        path = self.path(question)
        return _RANKED.validate_json(path.read_bytes()) if path.exists() else None

    def write(self, question: str, ranked: Ranked) -> None:
        """Save the search of a question."""
        self.folder.mkdir(parents=True, exist_ok=True)
        self.path(question).write_bytes(_RANKED.dump_json(ranked))


async def rank_sources(
    session: AsyncSession,
    question: str,
    models: Models,
    *,
    candidates: int,
) -> Ranked:
    """Every candidate for a question with its reranker score, best first."""
    search, cost = await rewrite_question(models.llm, question)
    if detect_language(question) != "en" and not cost.tokens_in:
        # The product falls back to the original question; a score must not hide that.
        raise RuntimeError("the language model is unreachable: questions cannot be rewritten")
    found = await search_candidates(
        session,
        search,
        models.embedder,
        limit=candidates,
        scope=SearchScope(tax_year=choose_tax_year(question, today=AS_OF).year),
    )
    await session.rollback()  # reranking takes longer than a transaction may sit idle
    if not found:
        return Ranked(search, [])
    return Ranked(search, await rerank(search.best, found, models.reranker, limit=candidates))


async def answer_case(
    session: AsyncSession, case: GoldenCase, ranked: Ranked, llm: LLM, options: AnswerOptions
) -> AnswerResult:
    """Answer one golden question from ranked passages, as the product would.

    A question the model cannot answer in a usable form counts as wrong.

    Raises:
        UpstreamUnavailableError: The model does not work at all, so nothing can be measured.
    """
    question = mask_identifiers(case.question)
    year = choose_tax_year(question, today=AS_OF)
    scope = SearchScope(tax_year=year.year, public_only=True)
    sources = await choose_sources(session, ranked.passages, scope=scope, options=options)
    await session.rollback()  # writing takes longer than a transaction may sit idle
    if sources:
        try:
            answer = await answer_from_sources(
                llm, question, sources, year=year, search=ranked.search
            )
        except UpstreamUnavailableError:
            await llm.structured(  # raises again if the model is down
                _Alive, prompt_id="alive", system="Reply with ok true.", user="ok?", max_tokens=20
            )
            nothing = refuse(question, year, RefusalReason.NOT_SUPPORTED)
            answer = replace(nothing, sources=tuple(sources))
            score = replace(
                score_answer(case, answer), refused=not case.should_refuse, refusal_right=False
            )
            return AnswerResult(case, ranked.search, answer, score, failed=True)
    else:
        reason = (
            RefusalReason.NOTHING_RELEVANT if ranked.passages else RefusalReason.NO_LAW_FOR_YEAR
        )
        answer = refuse(question, year, reason)
    return AnswerResult(case, ranked.search, answer, score_answer(case, answer))


def write_answer_report(
    out_dir: Path, results: Sequence[AnswerResult], *, config: dict[str, object]
) -> Path:
    """Write ``answers-<time>.json`` and ``.md``; the Markdown path is returned."""
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    path = out_dir / f"answers-{stamp}.md"
    path.write_text(_markdown(results, config, stamp), encoding="utf-8")
    payload = {"config": config, "cases": [_as_json(r) for r in results]}
    path.with_suffix(".json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1, default=str), encoding="utf-8"
    )
    return path


def _as_json(result: AnswerResult) -> dict[str, object]:
    answer = result.answer
    short = [
        replace(s, text=s.text.partition("\n")[0], amended_by=()) for s in answer.sources
    ]  # the place is enough to find the passage again
    return {
        "id": result.case.id,
        "question": result.case.question,
        "searched": result.search.best,
        "expected": result.case.expected_answer,
        "refusal": answer.refusal,
        "failed": result.failed,
        "asked_back": answer.clarifying_question,
        "claims": [asdict(c) for c in answer.claims],
        "removed": [asdict(c) for c in answer.removed],
        "sources": [f"{s.text} p.{s.page_start} [{s.source_version}] {s.score:.3f}" for s in short],
        "usage": asdict(answer.usage),
        "score": asdict(result.score),
    }


def _rows(scores: Sequence[AnswerScore]) -> list[tuple[str, tuple[int, int]]]:
    claims = sum(s.shown_claims for s in scores)
    return [
        ("Refused when it should", share(scores, _refused_rightly)),
        ("Answered when it should", share(scores, _answered_rightly)),
        ("Expected passage was among the sources", share(scores, lambda s: s.evidence_found)),
        ("Key figures right (answered, has figures)", share(scores, lambda s: s.figures_right)),
        ("Cites the expected passage (answered)", share(scores, lambda s: s.cites_expected)),
        (
            "Shown claims without a condition (own verifier)",
            (sum(s.supported_claims for s in scores), claims),
        ),
        ("Answer in the question's language", share(scores, lambda s: s.language_right)),
    ]


def _refused_rightly(score: AnswerScore) -> bool | None:
    return score.refused if score.evidence_found is None else None


def _answered_rightly(score: AnswerScore) -> bool | None:
    return not score.refused if score.evidence_found is not None else None


def _markdown(results: Sequence[AnswerResult], config: dict[str, object], stamp: str) -> str:
    reviewed = sum(r.case.reviewed for r in results)
    lines = [
        f"# Answer eval {stamp}",
        "",
        f"**Status: UNREVIEWED** ({reviewed} of {len(results)} cases checked by a tax "
        'professional). No judge model: "key figures" compares numbers only.',
        "",
        *(f"- {key}: {value}" for key, value in config.items()),
    ]
    seconds = [r.answer.usage.seconds for r in results if r.answer.usage.seconds]
    if seconds:
        lines.append(f"- median_llm_seconds: {median(seconds):.1f} (max {max(seconds):.1f})")
    lines += ["", "| Check | All | en | ur | roman_ur |", "|---|---|---|---|---|"]
    groups = [[r.score for r in results]] + [
        [r.score for r in results if r.case.language == language]
        for language in ("en", "ur", "roman_ur")
    ]
    columns = [_rows(group) for group in groups]
    for row, (name, _) in enumerate(columns[0]):
        cells = " | ".join("{} of {}".format(*column[row][1]) for column in columns)
        lines.append(f"| {name} | {cells} |")
    lines += ["", "## Wrong or missing", ""]
    for result in results:
        if problem := find_problem(result):
            shown = " ".join(c.text for c in result.answer.claims) or result.answer.refusal
            lines.append(f"- `{result.case.id}` {problem}: {shown}")
    return "\n".join(lines) + "\n"


def find_problem(result: AnswerResult) -> str | None:
    """What is wrong with an answer, in words, or ``None`` if nothing was found."""
    score = result.score
    if result.failed:
        return "the model gave no usable reply"
    if not score.refusal_right:
        kind = "answered but should refuse" if result.case.should_refuse else "refused"
        found = " although the passage was found" if score.evidence_found else ""
        return kind + found
    if score.figures_right is False:
        return f"expected {'; '.join(result.case.expected_answer)}"
    return "does not cite the expected passage" if score.cites_expected is False else None
