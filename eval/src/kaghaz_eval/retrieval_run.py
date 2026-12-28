"""Run the golden questions through a retriever and write a report."""

import asyncio
import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from statistics import median
from time import perf_counter

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import DocumentKind
from kaghaz.db.models import Chunk, Document
from kaghaz.rag.hybrid import hybrid_search, search_candidates
from kaghaz.rag.pipeline import Models
from kaghaz.rag.rerank import rerank
from kaghaz.rag.retrieve import keyword_search, vector_search
from kaghaz.rag.rewrite import rewrite_question
from kaghaz.rag.schemas import RetrievedChunk, SearchScope
from kaghaz.rag.timefilter import choose_tax_year, find_tax_years
from kaghaz_eval.metrics.retrieval import RetrievalScores, summarise
from kaghaz_eval.schemas import GoldenCase, Passage

DEPTH = 50
SHORTLIST = 25  # what the product reranks
VERSION_DEPTH = 10
AS_OF = date(2026, 12, 22)  # "now" for questions without a year; the golden set assumes it
STRATEGIES = (
    "vector",
    "bm25",
    "hybrid",
    "hybrid+year",
    "hybrid+year+rewrite",
    f"hybrid+year+rewrite+rerank{SHORTLIST}",
    f"hybrid+year+rewrite+rerank{DEPTH}",
)
PRODUCT_STRATEGY = f"hybrid+year+rewrite+rerank{SHORTLIST}"  # what the Ask page does


@dataclass(frozen=True, slots=True)
class CaseResult:
    """Rank of each expected passage, plus what came first (to explain misses)."""

    case: GoldenCase
    ranks: list[int | None]
    top: list[str]
    right_version: bool | None  # None: not a tax-year question


@dataclass(frozen=True, slots=True)
class YearCheck:
    """Tax year read from a question against the one the case expects (``None``: none named)."""

    case_id: str
    expected: int | None
    found: int | None


def in_force(hit: RetrievedChunk, year: int) -> bool:
    """Whether a passage belongs to the law of a tax year."""
    first, last = hit.tax_year_from, hit.tax_year_to
    return first is not None and first <= year and (last is None or year <= last)


def rank_of(
    passage: Passage, hits: Sequence[RetrievedChunk], year: int | None = None
) -> int | None:
    """1-based rank of the first hit that is this passage, in the edition for ``year`` if given."""
    for rank, hit in enumerate(hits, start=1):
        if year is not None and not in_force(hit, year):
            continue
        if passage.matches(title=hit.document_title, hierarchy=hit.hierarchy, text=hit.text):
            return rank
    return None


def uses_right_version(case: GoldenCase, hits: Sequence[RetrievedChunk]) -> bool | None:
    """Whether the first top-10 hit from the right place is also from the right edition.

    Not finding the place at all counts as wrong. ``None`` for cases about no particular year.
    """
    if case.tax_year is None or "tax-year" not in case.tags:
        return None
    for hit in hits[:VERSION_DEPTH]:
        if any(
            p.same_place(title=hit.document_title, hierarchy=hit.hierarchy)
            for p in case.expected_passages
        ):
            return in_force(hit, case.tax_year)
    return False


def check_years(cases: Sequence[GoldenCase]) -> list[YearCheck]:
    """Read the tax year from every question that names one, and from every one that does not."""
    checks = []
    for case in cases:
        years = find_tax_years(case.question, today=AS_OF)
        expected = case.tax_year if "tax-year" in case.tags else None
        checks.append(YearCheck(case.id, expected, years[0].value if years else None))
    return checks


async def missing_passages(session: AsyncSession, cases: Sequence[GoldenCase]) -> list[str]:
    """Expected passages that exist in no chunk: a broken case or a chunking bug."""
    rows = (
        await session.execute(
            select(Document.title, Chunk.hierarchy, Chunk.text).join(
                Document, Document.id == Chunk.document_id
            )
        )
    ).all()
    return [
        f"{case.id}: {passage.model_dump(exclude_none=True)}"
        for case in cases
        for passage in case.expected_passages
        if not any(passage.matches(title=t, hierarchy=h, text=x) for t, h, x in rows)
    ]


async def run_strategies(
    session: AsyncSession, models: Models, cases: Sequence[GoldenCase]
) -> tuple[dict[str, list[CaseResult]], dict[str, float]]:
    """Compare every strategy on every answerable case.

    ``year`` strategies search only the law of the tax year read from the question. ``rewrite``
    strategies add an English version of Urdu and Roman Urdu questions.

    Returns:
        Results per strategy, and the median seconds spent in each stage.
    """
    results: dict[str, list[CaseResult]] = {name: [] for name in STRATEGIES}
    timings: dict[str, list[float]] = {}
    embedder, reranker = models.embedder, models.reranker
    model_id = embedder.model_id
    for case in (c for c in cases if not c.should_refuse):
        question = case.question
        scope = SearchScope(tax_year=choose_tax_year(question, today=AS_OF).year)
        with _timed(timings, "embed"):
            vector = (await asyncio.to_thread(embedder.embed, [question]))[0]
        by_vector = await vector_search(session, vector, model_id=model_id, limit=DEPTH)
        by_keyword = await keyword_search(session, question, limit=DEPTH)
        fused = await hybrid_search(session, question, vector, model_id=model_id, limit=DEPTH)
        with _timed(timings, "hybrid+year"):
            dated = await hybrid_search(
                session, question, vector, model_id=model_id, limit=DEPTH, scope=scope
            )
        with _timed(timings, "rewrite"):
            search, cost = await rewrite_question(models.llm, question)
        if case.language != "en" and not cost.tokens_in:
            raise RuntimeError("the language model is unreachable: questions cannot be rewritten")
        found = await search_candidates(session, search, embedder, limit=DEPTH, scope=scope)
        # Scores are per passage, so the short list is scored once and shared by both variants.
        with _timed(timings, f"rerank{SHORTLIST}"):
            short = await rerank(search.best, found[:SHORTLIST], reranker, limit=DEPTH)
        with _timed(timings, f"rerank_next{DEPTH - SHORTLIST}"):
            rest = await rerank(search.best, found[SHORTLIST:], reranker, limit=DEPTH)
        full = sorted([*short, *rest], key=lambda h: h.score, reverse=True)
        rankings = (by_vector, by_keyword, fused, dated, found, short, full)
        for name, hits in zip(STRATEGIES, rankings, strict=True):
            ranks = [rank_of(p, hits, case.tax_year) for p in case.expected_passages]
            top = [f"{h.text.partition(chr(10))[0]} [{h.source_version}]" for h in hits[:3]]
            results[name].append(CaseResult(case, ranks, top, uses_right_version(case, hits)))
    return results, {stage: median(seconds) for stage, seconds in timings.items()}


@contextmanager
def _timed(timings: dict[str, list[float]], stage: str) -> Iterator[None]:
    start = perf_counter()
    yield
    timings.setdefault(stage, []).append(perf_counter() - start)


async def indexed_chunks(session: AsyncSession, model_id: str) -> int:
    """How many chunks have a vector from this model."""
    stmt = select(func.count()).select_from(Chunk).where(Chunk.embedding_model == model_id)
    return await session.scalar(stmt) or 0


async def index_version(session: AsyncSession, model_id: str) -> str:
    """Names the state of the law's index: a rebuild can leave the same number of chunks.

    Judgments do not count: they have an index of their own.
    """
    newest = await session.scalar(
        select(func.max(Document.indexed_at)).where(Document.kind != DocumentKind.JUDGMENT.value)
    )
    built = f", built {newest:%Y-%m-%dT%H:%M:%SZ}" if newest else ""
    return f"{await indexed_chunks(session, model_id)}{built}"


def by_language(results: Sequence[CaseResult]) -> dict[str, RetrievalScores]:
    """Scores overall and per question language."""
    groups = {"all": [r.ranks for r in results]}
    for result in results:
        groups.setdefault(result.case.language, []).append(result.ranks)
    return {name: summarise(ranks) for name, ranks in groups.items()}


def version_accuracy(results: Sequence[CaseResult]) -> tuple[int, int]:
    """Tax-year questions answered from the right edition, and how many there are."""
    checked = [r.right_version for r in results if r.right_version is not None]
    return sum(checked), len(checked)


def write_report(
    out_dir: Path,
    results: dict[str, list[CaseResult]],
    years: Sequence[YearCheck],
    *,
    config: dict[str, object],
) -> Path:
    """Write ``retrieval-<timestamp>.json`` and a readable ``.md`` next to it."""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    scores = {name: by_language(rows) for name, rows in results.items()}
    payload = {
        "created_at": stamp,
        "config": config,
        "metrics": {s: {k: asdict(v) for k, v in g.items()} for s, g in scores.items()},
        "right_version": {s: version_accuracy(rows) for s, rows in results.items()},
        "tax_year_detection": [asdict(y) for y in years],
        "cases": {
            s: [
                {"id": r.case.id, "ranks": r.ranks, "top": r.top, "right_version": r.right_version}
                for r in rows
            ]
            for s, rows in results.items()
        },
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"retrieval-{stamp}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path.with_suffix(".md").write_text(
        _markdown(scores, results, years, config, stamp), encoding="utf-8"
    )
    return path


def _markdown(
    scores: dict[str, dict[str, RetrievalScores]],
    results: dict[str, list[CaseResult]],
    years: Sequence[YearCheck],
    config: dict[str, object],
    stamp: str,
) -> str:
    reviewed = sum(r.case.reviewed for r in next(iter(results.values())))
    total = len(next(iter(results.values())))
    lines = [
        f"# Retrieval eval {stamp}",
        "",
        f"**Status: {'reviewed' if reviewed == total else 'UNREVIEWED'}** "
        f"({reviewed} of {total} cases checked by a tax professional).",
        "",
        *(f"- {key}: {value}" for key, value in config.items()),
        "",
        "| Strategy | Questions | Cases | recall@5 | recall@10 | MRR | nDCG@10 |",
        "|---|---|---|---|---|---|---|",
    ]
    for strategy, groups in scores.items():
        lines += [
            f"| {strategy} | {name} | {s.cases} | {s.recall_at_5:.3f} | {s.recall_at_10:.3f} "
            f"| {s.mrr:.3f} | {s.ndcg_at_10:.3f} |"
            for name, s in groups.items()
        ]
    lines += ["", *_year_lines(results, years)]
    for strategy, rows in results.items():
        lines += ["", f"## Not in the top 5: {strategy}", ""]
        misses = [r for r in rows if any(k is None or k > 5 for k in r.ranks)]  # noqa: PLR2004
        lines += [
            f"- `{r.case.id}` ranks {r.ranks}; first result: {r.top[0] if r.top else 'none'}"
            for r in misses
        ]
        lines += [] if misses else ["None."]
    return "\n".join(lines) + "\n"


def _year_lines(results: dict[str, list[CaseResult]], years: Sequence[YearCheck]) -> list[str]:
    wrong = [y for y in years if y.expected != y.found]
    lines = [
        "## Tax years",
        "",
        f"Tax year read correctly from {len(years) - len(wrong)} of {len(years)} questions "
        "(including questions that name none).",
        *(f"- `{y.case_id}`: expected {y.expected}, found {y.found}" for y in wrong),
        "",
        "| Strategy | Right edition used | Tax-year questions |",
        "|---|---|---|",
    ]
    for strategy, rows in results.items():
        right, total = version_accuracy(rows)
        lines.append(f"| {strategy} | {right} | {total} |")
    return lines
