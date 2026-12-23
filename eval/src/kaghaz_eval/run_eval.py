"""`kaghaz-eval` CLI: runs the golden set and writes a report to eval/reports/.

README and resume numbers come only from reports produced here.
"""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import typer

from kaghaz.core.config import get_settings
from kaghaz.db.session import create_engine, create_sessionmaker
from kaghaz.llm.adapter import LLM
from kaghaz.llm.factory import create_llm
from kaghaz.ml.embedder import BGE_M3_REVISION, SentenceTransformerEmbedder
from kaghaz.ml.reranker import BGE_RERANKER_REVISION, CrossEncoderReranker
from kaghaz.privacy.pii import mask_identifiers
from kaghaz.rag import generate, rewrite, verify
from kaghaz.rag.pipeline import AnswerOptions, Models
from kaghaz_eval.answer_run import (
    AnswerResult,
    RankCache,
    Ranked,
    answer_case,
    rank_sources,
    write_answer_report,
)
from kaghaz_eval.retrieval_run import (
    AS_OF,
    check_years,
    index_version,
    indexed_chunks,
    missing_passages,
    run_strategies,
    write_report,
)
from kaghaz_eval.schemas import GoldenCase, load_golden

app = typer.Typer(help="Kaghaz evaluation suite.", no_args_is_help=True)


async def _retrieval(cases: list[GoldenCase], out_dir: Path, git_sha: str) -> Path:
    settings = get_settings()
    models = Models(
        SentenceTransformerEmbedder(settings.embedding_model),
        CrossEncoderReranker(settings.reranker_model),
        create_llm(settings),
    )
    engine = create_engine(str(settings.database_url), pool_size=1)
    try:
        # No tenant bound: row-level security leaves only the public corpus visible.
        async with create_sessionmaker(engine)() as session:
            missing = await missing_passages(session, cases)
            if missing:
                raise typer.BadParameter("no chunk matches:\n" + "\n".join(missing))
            results, seconds = await run_strategies(session, models, cases)
            config: dict[str, object] = {
                "git_sha": git_sha,
                "as_of": AS_OF.isoformat(),
                "embedding_model": models.embedder.model_id,
                "reranker_model": models.reranker.model_id,
                "rewriter": f"{models.llm.model_id} v{rewrite.PROMPT_VERSION}",
                "median_seconds": {k: round(v, 3) for k, v in seconds.items()},
                "indexed_chunks": await indexed_chunks(session, models.embedder.model_id),
                "golden_cases": len(cases),
                "refusal_cases_not_scored_here": sum(c.should_refuse for c in cases),
            }
    finally:
        await engine.dispose()
    return write_report(out_dir, results, check_years(cases), config=config)


@app.command()
def retrieval(
    git_sha: Annotated[str, typer.Option(help="Commit the run belongs to.")],
    golden: Annotated[Path, typer.Option(help="Golden set.")] = Path("eval/golden.jsonl"),
    out_dir: Annotated[Path, typer.Option(help="Report folder.")] = Path("eval/reports"),
) -> None:
    """Score retrieval on the golden set with and without the tax-year filter and reranking."""
    path = asyncio.run(_retrieval(load_golden(golden), out_dir, git_sha))
    typer.echo(path.with_suffix(".md").read_text(encoding="utf-8"))
    typer.echo(f"report: {path}")


@dataclass(frozen=True, slots=True)
class RankedCases:
    """Reranked candidates per case, and what produced them."""

    ranked: list[Ranked]
    cache: RankCache


async def _rank(cases: list[GoldenCase], cache_dir: Path, llm: LLM) -> RankedCases:
    settings = get_settings()
    questions = [mask_identifiers(case.question) for case in cases]
    engine = create_engine(str(settings.database_url), pool_size=1)
    try:
        async with create_sessionmaker(engine)() as session:
            embedding_model = f"{settings.embedding_model}@{BGE_M3_REVISION[:8]}"
            cache = RankCache(
                cache_dir,
                embedding_model,
                f"{settings.reranker_model}@{BGE_RERANKER_REVISION[:8]}",
                settings.rerank_candidates,
                await index_version(session, embedding_model),
                f"{llm.model_id} v{rewrite.PROMPT_VERSION}",
            )
            missing = [q for q in questions if cache.read(q) is None]
            if missing:  # the search models need gigabytes: load them only for new questions
                models = Models(
                    SentenceTransformerEmbedder(settings.embedding_model),
                    CrossEncoderReranker(settings.reranker_model),
                    llm,
                )
                for question in missing:
                    ranked = await rank_sources(
                        session, question, models, candidates=cache.candidates
                    )
                    cache.write(question, ranked)
    finally:
        await engine.dispose()
    saved = (cache.read(q) for q in questions)
    return RankedCases([r for r in saved if r is not None], cache)


async def _answers(cases: list[GoldenCase], out_dir: Path, git_sha: str, cache_dir: Path) -> Path:
    settings = get_settings()
    options = AnswerOptions.from_settings(settings)
    llm = create_llm(settings)
    ranked = await _rank(cases, cache_dir, llm)
    results: list[AnswerResult] = []
    engine = create_engine(str(settings.database_url), pool_size=1)
    try:
        async with create_sessionmaker(engine)() as session:
            for case, found in zip(cases, ranked.ranked, strict=True):
                results.append(await answer_case(session, case, found, llm, options))
                typer.echo(f"{len(results)}/{len(cases)} {case.id}")
    finally:
        await engine.dispose()
    config: dict[str, object] = {
        "git_sha": git_sha,
        "as_of": AS_OF.isoformat(),
        "llm": llm.model_id,
        "answer_prompt": generate.PROMPT_VERSION,
        "verify_prompt": verify.PROMPT_VERSION,
        "rewrite_prompt": rewrite.PROMPT_VERSION,
        "sources": options.sources,
        "rerank_candidates": options.candidates,
        "min_score": options.min_score,
        "reranker_model": ranked.cache.reranker_model,
        "indexed_chunks": ranked.cache.index_version,
        "golden_cases": len(cases),
    }
    return write_answer_report(out_dir, results, config=config)


@app.command()
def rank(
    golden: Annotated[Path, typer.Option(help="Golden set.")] = Path("eval/golden.jsonl"),
    cache_dir: Annotated[Path, typer.Option(help="Reranked passages.")] = Path("eval/.cache"),
) -> None:
    """Search and rerank every golden question ahead of time, for ``answers``."""
    ranked = asyncio.run(_rank(load_golden(golden), cache_dir, create_llm(get_settings())))
    typer.echo(f"{len(ranked.ranked)} questions ranked")


@app.command()
def answers(
    git_sha: Annotated[str, typer.Option(help="Commit the run belongs to.")],
    golden: Annotated[Path, typer.Option(help="Golden set.")] = Path("eval/golden.jsonl"),
    out_dir: Annotated[Path, typer.Option(help="Report folder.")] = Path("eval/reports"),
    cache_dir: Annotated[Path, typer.Option(help="Reranked passages.")] = Path("eval/.cache"),
    only: Annotated[str, typer.Option(help="Only cases whose id contains this.")] = "",
) -> None:
    """Answer the golden questions and check refusals, figures and citations."""
    cases = [case for case in load_golden(golden) if only in case.id]
    path = asyncio.run(_answers(cases, out_dir, git_sha, cache_dir))
    typer.echo(path.read_text(encoding="utf-8"))
    typer.echo(f"report: {path}")


@app.command()
def full() -> None:
    """Run every metric and write a versioned report (milestone 14)."""
    raise typer.Exit(code=1)
