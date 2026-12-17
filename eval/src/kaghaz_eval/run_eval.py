"""`kaghaz-eval` CLI: runs the golden set and writes a report to eval/reports/.

README and resume numbers come only from reports produced here.
"""

import typer

app = typer.Typer(help="Kaghaz evaluation suite.", no_args_is_help=True)


@app.command()
def retrieval() -> None:
    """Compare vector, BM25, hybrid and hybrid+rerank retrieval (milestone 4)."""
    raise typer.Exit(code=1)


@app.command()
def full() -> None:
    """Run every metric and write a versioned report (milestone 14)."""
    raise typer.Exit(code=1)
