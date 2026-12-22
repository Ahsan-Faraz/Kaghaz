"""Run the golden questions through a retriever and write a report."""

import asyncio
import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from time import perf_counter

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.db.models import Chunk, Document
from kaghaz.ml.embedder import Embedder
from kaghaz.ml.reranker import Reranker
from kaghaz.rag.hybrid import hybrid_search
from kaghaz.rag.rerank import rerank
from kaghaz.rag.retrieve import keyword_search, vector_search
from kaghaz.rag.schemas import RetrievedChunk
from kaghaz_eval.metrics.retrieval import RetrievalScores, summarise
from kaghaz_eval.schemas import GoldenCase, Passage

DEPTH = 50
STRATEGIES = ("vector", "bm25", "hybrid", "hybrid+rerank")


@dataclass(frozen=True, slots=True)
class CaseResult:
    """Rank of each expected passage, plus what came first (to explain misses)."""

    case: GoldenCase
    ranks: list[int | None]
    top: list[str]


def rank_of(passage: Passage, hits: Sequence[RetrievedChunk]) -> int | None:
    """1-based rank of the first hit that is this passage."""
    for rank, hit in enumerate(hits, start=1):
        if passage.matches(title=hit.document_title, hierarchy=hit.hierarchy, text=hit.text):
            return rank
    return None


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
    session: AsyncSession, embedder: Embedder, reranker: Reranker, cases: Sequence[GoldenCase]
) -> tuple[dict[str, list[CaseResult]], dict[str, float]]:
    """Compare vector, BM25, hybrid and hybrid + rerank on every answerable case.

    Returns:
        Results per strategy, and the median seconds spent in each stage.
    """
    results: dict[str, list[CaseResult]] = {name: [] for name in STRATEGIES}
    timings: dict[str, list[float]] = {}
    for case in (c for c in cases if not c.should_refuse):
        question = case.question
        with _timed(timings, "embed"):
            vector = (await asyncio.to_thread(embedder.embed, [question]))[0]
        with _timed(timings, "vector"):
            by_vector = await vector_search(
                session, vector, model_id=embedder.model_id, limit=DEPTH
            )
        with _timed(timings, "bm25"):
            by_keyword = await keyword_search(session, question, limit=DEPTH)
        with _timed(timings, "hybrid"):  # the function the product calls, all searches included
            fused = await hybrid_search(
                session, question, vector, model_id=embedder.model_id, limit=DEPTH
            )
        with _timed(timings, "rerank"):
            reranked = await rerank(question, fused, reranker, limit=DEPTH)
        rankings = (by_vector, by_keyword, fused, reranked)
        for name, hits in zip(STRATEGIES, rankings, strict=True):
            ranks = [rank_of(p, hits) for p in case.expected_passages]
            top = [h.text.split("\n", 1)[0] for h in hits[:3]]
            results[name].append(CaseResult(case, ranks, top))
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


def by_language(results: Sequence[CaseResult]) -> dict[str, RetrievalScores]:
    """Scores overall and per question language."""
    groups = {"all": [r.ranks for r in results]}
    for result in results:
        groups.setdefault(result.case.language, []).append(result.ranks)
    return {name: summarise(ranks) for name, ranks in groups.items()}


def write_report(
    out_dir: Path, results: dict[str, list[CaseResult]], *, config: dict[str, object]
) -> Path:
    """Write ``retrieval-<timestamp>.json`` and a readable ``.md`` next to it."""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    scores = {name: by_language(rows) for name, rows in results.items()}
    payload = {
        "created_at": stamp,
        "config": config,
        "metrics": {s: {k: asdict(v) for k, v in g.items()} for s, g in scores.items()},
        "cases": {
            s: [{"id": r.case.id, "ranks": r.ranks, "top": r.top} for r in rows]
            for s, rows in results.items()
        },
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"retrieval-{stamp}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path.with_suffix(".md").write_text(_markdown(scores, results, config, stamp), encoding="utf-8")
    return path


def _markdown(
    scores: dict[str, dict[str, RetrievalScores]],
    results: dict[str, list[CaseResult]],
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
    for strategy, rows in results.items():
        lines += ["", f"## Not in the top 5: {strategy}", ""]
        misses = [r for r in rows if any(k is None or k > 5 for k in r.ranks)]  # noqa: PLR2004
        lines += [
            f"- `{r.case.id}` ranks {r.ranks}; first result: {r.top[0] if r.top else 'none'}"
            for r in misses
        ]
        lines += [] if misses else ["None."]
    return "\n".join(lines) + "\n"
