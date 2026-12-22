"""`kaghaz-eval` CLI: runs the golden set and writes a report to eval/reports/.

README and resume numbers come only from reports produced here.
"""

import asyncio
from pathlib import Path
from typing import Annotated

import typer

from kaghaz.core.config import get_settings
from kaghaz.db.session import create_engine, create_sessionmaker
from kaghaz.ml.embedder import SentenceTransformerEmbedder
from kaghaz.ml.reranker import CrossEncoderReranker
from kaghaz_eval.retrieval_run import (
    AS_OF,
    check_years,
    indexed_chunks,
    missing_passages,
    run_strategies,
    write_report,
)
from kaghaz_eval.schemas import GoldenCase, load_golden

app = typer.Typer(help="Kaghaz evaluation suite.", no_args_is_help=True)


async def _retrieval(cases: list[GoldenCase], out_dir: Path, git_sha: str) -> Path:
    settings = get_settings()
    embedder = SentenceTransformerEmbedder(settings.embedding_model)
    reranker = CrossEncoderReranker(settings.reranker_model)
    engine = create_engine(str(settings.database_url), pool_size=1)
    try:
        # No tenant bound: row-level security leaves only the public corpus visible.
        async with create_sessionmaker(engine)() as session:
            missing = await missing_passages(session, cases)
            if missing:
                raise typer.BadParameter("no chunk matches:\n" + "\n".join(missing))
            results, seconds = await run_strategies(session, embedder, reranker, cases)
            config: dict[str, object] = {
                "git_sha": git_sha,
                "as_of": AS_OF.isoformat(),
                "embedding_model": embedder.model_id,
                "reranker_model": reranker.model_id,
                "median_seconds": {k: round(v, 3) for k, v in seconds.items()},
                "indexed_chunks": await indexed_chunks(session, embedder.model_id),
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


@app.command()
def full() -> None:
    """Run every metric and write a versioned report (milestone 14)."""
    raise typer.Exit(code=1)
