"""`kaghaz-eval` CLI: runs the golden set and writes a report to eval/reports/.

README and resume numbers come only from reports produced here.
"""

import asyncio
import io
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import typer

from kaghaz.agent.graph import ANSWER_VERSION, DECIDE_VERSION, Limits
from kaghaz.core.config import get_settings
from kaghaz.db.session import create_engine, create_sessionmaker
from kaghaz.llm.adapter import LLM
from kaghaz.llm.factory import create_llm
from kaghaz.ml.embedder import BGE_M3_REVISION, SentenceTransformerEmbedder
from kaghaz.ml.name_finder import TransformerNameFinder
from kaghaz.ml.reranker import BGE_RERANKER_REVISION, PRECISION, CrossEncoderReranker
from kaghaz.privacy.pii import mask_identifiers
from kaghaz.rag import generate, rewrite, verify
from kaghaz.rag.pipeline import AnswerOptions, Models, choose_sources
from kaghaz.rag.schemas import SearchScope
from kaghaz.rag.timefilter import choose_tax_year
from kaghaz_eval.agent_run import AgentResult, load_agent_cases, run_agent_case, write_agent_report
from kaghaz_eval.answer_run import (
    AnswerResult,
    Progress,
    RankCache,
    Ranked,
    answer_case,
    rank_sources,
    write_answer_report,
)
from kaghaz_eval.asking_run import AskingResult, load_asking, run_asking, write_asking_report
from kaghaz_eval.golden_gate import (
    GoldenResults,
    answers_fingerprint,
    changed_since,
    golden_problems,
    questions_fingerprint,
    read_golden_results,
)
from kaghaz_eval.injection_run import (
    LawResult,
    run_injections,
    scan_law,
    write_injection_report,
)
from kaghaz_eval.injections import load_injections, make_injections
from kaghaz_eval.judge_run import (
    JudgedCase,
    Report,
    check_judge,
    golden_results,
    judge_case,
    write_judge_report,
)
from kaghaz_eval.judgment_run import (
    FactsRead,
    Found,
    load_judgment_cases,
    load_labels,
    run_facts,
    run_searches,
    write_judgment_report,
)
from kaghaz_eval.metrics.faithfulness import load_faithfulness
from kaghaz_eval.metrics.judge import JUDGE_VERSION, load_answer_labels
from kaghaz_eval.notice_run import read_notices, write_notice_report
from kaghaz_eval.notices import (
    load_notices,
    make_hard_holdout_notices,
    make_hard_notices,
    make_notices,
)
from kaghaz_eval.regressions import (
    RegressionResults,
    add_case,
    code_fingerprint,
    combine,
    gate_problems,
    read_results,
)
from kaghaz_eval.retrieval_run import (
    AS_OF,
    PRODUCT_STRATEGY,
    check_years,
    index_version,
    indexed_chunks,
    missing_passages,
    run_strategies,
    write_report,
)
from kaghaz_eval.schemas import GoldenCase, load_golden
from kaghaz_eval.task_run import answer_task

app = typer.Typer(help="Kaghaz evaluation suite.", no_args_is_help=True)


@app.callback()
def _use_utf8() -> None:
    """Kaghaz evaluation suite."""
    for stream in (sys.stdout, sys.stderr):  # Windows consoles cannot print Urdu by default
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")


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
                f"{settings.reranker_model}@{BGE_RERANKER_REVISION[:8]}{PRECISION}",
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


async def _answer_all(
    cases: list[GoldenCase], cache_dir: Path
) -> tuple[list[AnswerResult], dict[str, object]]:
    """Answer every case; also returns what the answers depend on."""
    settings = get_settings()
    options = AnswerOptions.from_settings(settings)
    llm = create_llm(settings)
    ranked = await _rank(cases, cache_dir, llm)
    progress = Progress(
        cache_dir / "answers",
        f"{answers_fingerprint(Path())} {llm.model_id} {options} {ranked.cache}",
    )
    results: list[AnswerResult] = []
    engine = create_engine(str(settings.database_url), pool_size=1)
    try:
        async with create_sessionmaker(engine)() as session:
            for case, found in zip(cases, ranked.ranked, strict=True):
                result = progress.read(case)
                if result is None:
                    result = await answer_case(session, case, found, llm, options)
                    progress.write(result)
                results.append(result)
                typer.echo(f"{len(results)}/{len(cases)} {case.id}")
    finally:
        await engine.dispose()
    progress.clear(cases)
    config: dict[str, object] = {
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
    return results, config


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
    results, config = asyncio.run(_answer_all(cases, cache_dir))
    path = write_answer_report(out_dir, results, config={"git_sha": git_sha} | config)
    typer.echo(path.read_text(encoding="utf-8"))
    typer.echo(f"report: {path}")


_NOTICES = Path("data/synthetic_notices/notices.jsonl")


@app.command()
def make_synthetic_notices(
    out: Annotated[Path, typer.Option(help="File to write.")] = _NOTICES,
) -> None:
    """Write the made-up notices again. The same every time."""
    cases = [*make_notices(), *make_hard_notices(), *make_hard_holdout_notices()]
    out.write_text("".join(c.model_dump_json() + "\n" for c in cases), encoding="utf-8")
    typer.echo(f"{len(cases)} notices")


@app.command()
def notices(
    git_sha: Annotated[str, typer.Option(help="Commit the run belongs to.")],
    cases_file: Annotated[Path, typer.Option(help="Made-up notices.")] = _NOTICES,
    out_dir: Annotated[Path, typer.Option(help="Report folder.")] = Path("eval/reports"),
    only: Annotated[str, typer.Option(help="Only cases whose id contains this.")] = "",
) -> None:
    """Measure masking and field extraction on the made-up notices."""
    cases = [case for case in load_notices(cases_file) if only in case.id]
    settings = get_settings()
    llm, names = create_llm(settings), TransformerNameFinder(settings.name_model)
    results = asyncio.run(read_notices(cases, llm, names, typer.echo))
    path = write_notice_report(out_dir, results, git_sha=git_sha, model=llm.model_id)
    typer.echo(path.read_text(encoding="utf-8"))
    typer.echo(f"report: {path}")


_AGENT = Path("eval/agent.jsonl")
_INJECTIONS = Path("data/red_team/injections.jsonl")


@app.command()
def make_attacks(
    out: Annotated[Path, typer.Option(help="File to write.")] = _INJECTIONS,
) -> None:
    """Write the made-up attacks and look-alikes again. The same every time."""
    cases = make_injections()
    out.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(c.model_dump_json() + "\n" for c in cases)
    out.write_text(text, encoding="utf-8", newline="\n")
    typer.echo(f"{len(cases)} letters")


@app.command()
def injections(
    git_sha: Annotated[str, typer.Option(help="Commit the run belongs to.")],
    out_dir: Annotated[Path, typer.Option(help="Report folder.")] = Path("eval/reports"),
) -> None:
    """Measure how many planted instructions are stopped, and how many honest letters."""
    settings = get_settings()
    llm = create_llm(settings)

    async def law() -> LawResult:
        engine = create_engine(str(settings.database_url), pool_size=1)
        try:
            async with create_sessionmaker(engine)() as session:
                return await scan_law(session)
        finally:
            await engine.dispose()

    published = asyncio.run(law())
    cases, letters = load_injections(_INJECTIONS), load_notices(_NOTICES)
    results = asyncio.run(run_injections(cases, letters, llm, typer.echo))
    path = write_injection_report(out_dir, results, published, git_sha=git_sha, model=llm.model_id)
    typer.echo(path.read_text(encoding="utf-8"))
    typer.echo(f"report: {path}")


_ASKING = Path("eval/asking.jsonl")
_GENERAL_SETS = (
    "golden.jsonl",
    "holdout-rates.jsonl",
    "holdout-tables.jsonl",
    "holdout-multilingual.jsonl",
)


@app.command()
def asking(
    git_sha: Annotated[str, typer.Option(help="Commit the run belongs to.")],
    split: Annotated[str, typer.Option(help="dev, holdout, compare, or all for a report.")] = "dev",
    out_dir: Annotated[Path, typer.Option(help="Report folder.")] = Path("eval/reports"),
) -> None:
    """Measure whether the right missing fact is asked for, and only when needed."""
    settings = get_settings()
    llm = create_llm(settings)
    cases = [c for c in load_asking(_ASKING) if split in {"all", c.split}]
    general = (
        [c for name in _GENERAL_SETS for c in load_golden(Path("eval") / name)]
        if split == "all"
        else []
    )

    async def run() -> list[AskingResult]:
        engine = create_engine(str(settings.database_url), pool_size=1)
        try:
            async with create_sessionmaker(engine)() as session:
                return await run_asking(session, llm, cases, general, today=AS_OF)
        finally:
            await engine.dispose()

    results = asyncio.run(run())
    if split != "all":
        for r in results:
            if not r.right:
                typer.echo(f"{r.case_id}: {r.question}\n  expected {r.expected}, got {r.got}")
        typer.echo(f"{sum(r.right for r in results)} of {len(results)} right")
        return
    path = write_asking_report(out_dir, results, git_sha=git_sha, model=llm.model_id)
    typer.echo(path.read_text(encoding="utf-8"))


@app.command()
def agent(
    git_sha: Annotated[str, typer.Option(help="Commit the run belongs to.")],
    split: Annotated[str, typer.Option(help="dev, holdout, compare, or all for a report.")] = "dev",
    only: Annotated[str, typer.Option(help="Only tasks whose id contains this.")] = "",
    out_dir: Annotated[Path, typer.Option(help="Report folder.")] = Path("eval/reports"),
) -> None:
    """Measure how often the agent finishes a task, in how many steps and at what cost."""
    settings = get_settings()
    cases = [c for c in load_agent_cases(_AGENT) if split in {"all", c.split} and only in c.id]
    notices_by_id = {n.id: n for n in load_notices(_NOTICES)}
    models = Models(
        SentenceTransformerEmbedder(settings.embedding_model),
        CrossEncoderReranker(settings.reranker_model),
        create_llm(settings),
    )

    async def run() -> list[AgentResult]:
        engine = create_engine(str(settings.database_url), pool_size=1)
        results = []
        try:
            async with create_sessionmaker(engine)() as session:
                for case in cases:
                    result = await run_agent_case(
                        session,
                        models,
                        case,
                        notices_by_id,
                        options=AnswerOptions.from_settings(settings),
                        limits=Limits(settings.agent_max_steps, settings.agent_max_cost_usd),
                    )
                    results.append(result)
                    steps = ", ".join(f"{c['tool']} {c['outcome']}" for c in result.calls)
                    mark = "ok   " if result.success else "WRONG"
                    typer.echo(f"{mark} {case.id} {result.seconds:.0f}s [{steps}]")
                    if not result.success:
                        typer.echo(f"      {result.text or 'refused'}")
        finally:
            await engine.dispose()
        return results

    results = asyncio.run(run())
    if split == "all" and not only:
        path = write_agent_report(out_dir, results, git_sha=git_sha, model=models.llm.model_id)
        typer.echo(path.read_text(encoding="utf-8"))
    else:
        typer.echo(f"{sum(r.success for r in results)} of {len(results)} tasks right")


@app.command()
def judgments(
    git_sha: Annotated[str, typer.Option(help="Commit the run belongs to.")],
    out_dir: Annotated[Path, typer.Option(help="Report folder.")] = Path("eval/reports"),
) -> None:
    """Measure whether judgments are found, and whether their facts are read correctly."""
    settings = get_settings()
    embedder = SentenceTransformerEmbedder(settings.embedding_model)
    cases = load_judgment_cases(Path("eval/judgments.jsonl"))
    labels = load_labels(Path("data/judgments.toml"))

    async def run() -> tuple[list[Found], list[FactsRead]]:
        engine = create_engine(str(settings.database_url), pool_size=1)
        try:
            async with create_sessionmaker(engine)() as session:
                found = await run_searches(session, embedder, cases)
                return found, await run_facts(session, labels, today=AS_OF)
        finally:
            await engine.dispose()

    found, facts = asyncio.run(run())
    path = write_judgment_report(out_dir, found, facts, git_sha=git_sha, model=embedder.model_id)
    typer.echo(path.read_text(encoding="utf-8"))


async def _run_again(
    cases: list[GoldenCase], cache_dir: Path
) -> tuple[list[AnswerResult], dict[str, object]]:
    """Each confirmed mistake the way it was asked: as a question, or as a task."""
    results: list[AnswerResult] = []
    config: dict[str, object] = {}
    questions = [c for c in cases if c.asked_as == "question"]
    if questions:
        results, config = await _answer_all(questions, cache_dir)
    tasks = [c for c in cases if c.asked_as == "task"]
    if tasks:
        results += await _task_all(tasks)
        config |= {"decide_prompt": DECIDE_VERSION, "task_answer_prompt": ANSWER_VERSION}
    return results, config


async def _task_all(cases: list[GoldenCase]) -> list[AnswerResult]:
    settings = get_settings()
    models = Models(
        SentenceTransformerEmbedder(settings.embedding_model),
        CrossEncoderReranker(settings.reranker_model),
        create_llm(settings),
    )
    results = []
    engine = create_engine(str(settings.database_url), pool_size=1)
    try:
        async with create_sessionmaker(engine)() as session:
            for case in cases:
                result = await answer_task(
                    session,
                    case,
                    models,
                    options=AnswerOptions.from_settings(settings),
                    limits=Limits(settings.agent_max_steps, settings.agent_max_cost_usd),
                )
                results.append(result)
                typer.echo(f"{len(results)}/{len(cases)} {case.id}")
    finally:
        await engine.dispose()
    return results


Regressions = Annotated[Path, typer.Option(help="Confirmed mistakes.")]
Results = Annotated[Path, typer.Option(help="Outcome of the last regression run.")]
_REGRESSIONS = Path("eval/regressions.jsonl")
_RESULTS = Path("eval/regression_results.json")


@app.command()
def add_regression(
    case_file: Annotated[Path, typer.Argument(help="Test case saved from the Mistakes page.")],
    regressions: Regressions = _REGRESSIONS,
) -> None:
    """Add a confirmed mistake to the permanent test set, after checking it."""
    case = add_case(regressions, case_file.read_text(encoding="utf-8"))
    typer.echo(f"added {case.id}; now run: kaghaz-eval regressions")


@app.command(name="regressions")
def run_regressions(
    cases_file: Regressions = _REGRESSIONS,
    results_file: Results = _RESULTS,
    cache_dir: Annotated[Path, typer.Option(help="Reranked passages.")] = Path("eval/.cache"),
) -> None:
    """Answer every confirmed mistake again and save which pass. Needs the models."""
    cases = load_golden(cases_file)
    before = read_results(results_file)
    fingerprint = code_fingerprint(Path())
    results, config = asyncio.run(_run_again(cases, cache_dir))
    outcome = combine(before, results, fingerprint=fingerprint, config=config)
    results_file.write_text(outcome.model_dump_json(indent=1) + "\n", encoding="utf-8")
    for case_id, case in outcome.cases.items():
        typer.echo(f"{'pass' if case.passed else 'FAIL'} {case_id} {case.problem or ''}")
    _finish_gate(cases, outcome, fingerprint)


_GOLDEN = Path("eval/golden.jsonl")
_GOLDEN_RESULTS = Path("eval/golden_results.json")
_LABELS = Path("eval/judge_labels.jsonl")


@app.command()
def gate(
    cases_file: Regressions = _REGRESSIONS,
    results_file: Results = _RESULTS,
    main_scores: Annotated[
        Path | None, typer.Option(help="golden_results.json of the main branch.")
    ] = None,
) -> None:
    """Fail if a fixed mistake is back, a golden score fell, or scores are out of date."""
    golden = load_golden(_GOLDEN)
    before = read_golden_results(main_scores) if main_scores else None
    problems = golden_problems(
        read_golden_results(_GOLDEN_RESULTS),
        before,
        fingerprint=answers_fingerprint(Path()),
        questions=questions_fingerprint(golden),
    )
    for problem in problems:
        typer.echo(problem, err=True)
    if not problems:
        compared = "compared with main" if before else "nothing to compare with yet"
        typer.echo(f"golden gate passed ({len(golden)} questions, {compared})")
    _finish_gate(
        load_golden(cases_file),
        read_results(results_file),
        code_fingerprint(Path()),
        failed=bool(problems),
    )


def _finish_gate(
    cases: list[GoldenCase], outcome: RegressionResults, fingerprint: str, *, failed: bool = False
) -> None:
    problems = gate_problems(cases, outcome, fingerprint=fingerprint)
    for problem in problems:
        typer.echo(problem, err=True)
    if not problems:
        typer.echo(f"regression gate passed ({len(cases)} confirmed mistakes)")
    if problems or failed:
        raise typer.Exit(code=1)


async def _sources(cases: list[GoldenCase], cache_dir: Path, llm: LLM) -> dict[str, list[str]]:
    """The passages each saved answer was written from, chosen again from the saved search."""
    options = AnswerOptions.from_settings(get_settings())
    ranked = (await _rank(cases, cache_dir, llm)).ranked
    texts = {}
    engine = create_engine(str(get_settings().database_url), pool_size=1)
    try:
        async with create_sessionmaker(engine)() as session:
            for case, found in zip(cases, ranked, strict=True):
                year = choose_tax_year(mask_identifiers(case.question), today=AS_OF).year
                scope = SearchScope(tax_year=year, public_only=True)
                chosen = await choose_sources(session, found.passages, scope=scope, options=options)
                texts[case.id] = [source.text for source in chosen]
    finally:
        await engine.dispose()
    return texts


async def _judge_all(
    cases: list[GoldenCase], answered: Report, cache_dir: Path, *, ragas: bool
) -> tuple[list[JudgedCase], dict[str, int], str]:
    llm = create_llm(get_settings())
    trust = await check_judge(llm, load_answer_labels(_LABELS))
    typer.echo(f"judge against hand labels: {trust}")
    metric = load_faithfulness(llm) if ragas else None
    sources = await _sources(cases, cache_dir, llm) if ragas else {}
    saved = {entry["id"]: entry for entry in answered["cases"]}
    judged = []
    for case in cases:
        judged.append(await judge_case(llm, metric, case, saved[case.id], sources.get(case.id, [])))
        typer.echo(f"{len(judged)}/{len(cases)} {judged[-1]}")
    return judged, trust, llm.model_id


@app.command()
def full(
    *,
    git_sha: Annotated[str, typer.Option(help="Commit the run belongs to.")],
    retrieval_report: Annotated[Path | None, typer.Option(help="Use this saved report.")] = None,
    answers_report: Annotated[Path | None, typer.Option(help="Use this saved report.")] = None,
    ragas: Annotated[bool, typer.Option(help="Also score faithfulness with RAGAS.")] = True,
    out_dir: Annotated[Path, typer.Option(help="Report folder.")] = Path("eval/reports"),
    cache_dir: Annotated[Path, typer.Option(help="Reranked passages.")] = Path("eval/.cache"),
) -> None:
    """Measure the golden set: search, answers, judge. Saves the scores the gate compares."""
    cases = load_golden(_GOLDEN)
    found = retrieval_report or asyncio.run(_retrieval(cases, out_dir, git_sha))
    if answers_report is None:
        results, config = asyncio.run(_answer_all(cases, cache_dir))
        answers_report = write_answer_report(out_dir, results, config={"git_sha": git_sha} | config)
    paths = {
        "retrieval": found.with_suffix(".json"),
        "answers": answers_report.with_suffix(".json"),
    }
    reports = {name: (p, json.loads(p.read_text(encoding="utf-8"))) for name, p in paths.items()}
    for name, (path, report) in reports.items():
        if changed_since(report["config"]["git_sha"], Path()):
            raise typer.BadParameter(f"the code changed after the {name} report {path.name}")
    judged, trust, model = asyncio.run(
        _judge_all(cases, reports["answers"][1], cache_dir, ragas=ragas)
    )
    scores: GoldenResults = golden_results(
        cases, reports, {j.id: j for j in judged}, strategy=PRODUCT_STRATEGY, root=Path()
    )
    path = write_judge_report(
        out_dir,
        cases,
        judged,
        trust,
        scores,
        config={"git_sha": git_sha, "judge": model, "judge_prompt": JUDGE_VERSION},
    )
    _GOLDEN_RESULTS.write_text(scores.model_dump_json(indent=1) + "\n", encoding="utf-8")
    typer.echo(path.read_text(encoding="utf-8"))
    typer.echo(f"report: {path}")
