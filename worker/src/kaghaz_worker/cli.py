"""Operator CLI for the public law corpus.

    uv run kaghaz-corpus ingest --manifest data/corpus.toml [--inline]
    uv run kaghaz-corpus index [--rebuild]
    uv run kaghaz-corpus versions --manifest data/corpus.toml
    uv run kaghaz-corpus judgments --manifest data/judgments.toml [--rebuild]
    uv run kaghaz-corpus search "time limit to file an appeal in tax year 2026"
    uv run kaghaz-corpus ask "advance tax on buying property in tax year 2024"
    docker compose run --rm -v ./data/package:/package setup kaghaz-corpus export /package/<name>

Reads PDFs listed in the manifest from data/raw/, validates and stores them as public
documents (role kaghaz_ingest), then queues ingestion (or runs it inline with --inline).
"""

import argparse
import time
import tomllib
from datetime import date, datetime
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, HttpUrl
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.config import get_settings
from kaghaz.core.enums import DocumentKind, DocumentStatus
from kaghaz.core.logging import configure_logging
from kaghaz.db.models import Document
from kaghaz.ingest.embed import IndexStatus, index_document
from kaghaz.ingest.intake import stage_file
from kaghaz.ingest.pipeline import ingest_document, refresh_tables
from kaghaz.ingest.versions import apply_versions
from kaghaz.jobs.queue import CeleryJobQueue
from kaghaz.rag.hybrid import hybrid_search
from kaghaz.rag.pipeline import AnswerOptions, answer_question
from kaghaz.rag.schemas import SearchScope
from kaghaz.rag.timefilter import amendment_notes, choose_tax_year
from kaghaz_worker.judgments import load_judgments, publish_judgments
from kaghaz_worker.runtime import WorkerRuntime, get_runtime
from kaghaz_worker.setup import export

_PAKISTAN = ZoneInfo("Asia/Karachi")  # tax years start at midnight local time


class CorpusEntry(BaseModel):
    """One manifest entry (also documented in data/SOURCES.md)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    file: str = Field(pattern=r"^[A-Za-z0-9._-]+\.pdf$")
    title: str = Field(min_length=3, max_length=300)
    kind: Literal["law", "sro", "circular", "finance_act"]
    source_url: HttpUrl
    source_version: str | None = Field(default=None, max_length=100)
    language: Literal["en", "ur", "mixed"] = "en"  # picks the OCR model (en -> eng)
    published_at: date | None = None
    effective_from: date | None = None
    effective_to: date | None = None


class Manifest(BaseModel):
    """The corpus manifest file."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    document: list[CorpusEntry]


async def _register(
    session: AsyncSession, runtime: WorkerRuntime, entry: CorpusEntry, raw_dir: Path
) -> tuple[Document, bool]:
    settings = runtime.settings
    staged = stage_file(
        runtime.store,
        raw_dir / entry.file,
        tenant_id=None,
        max_bytes=settings.corpus_max_mb * 1_048_576,
        max_pages=settings.corpus_max_pages,
    )
    sha = bytes.fromhex(staged.info.sha256_hex)
    existing = (
        await session.scalars(
            select(Document).where(Document.tenant_id.is_(None), Document.sha256 == sha)
        )
    ).first()
    if existing is not None:
        if existing.language != entry.language:
            existing.language = entry.language
            await session.commit()
        return existing, False
    document = Document(
        tenant_id=None,
        kind=DocumentKind(entry.kind).value,
        title=entry.title,
        language=entry.language,
        source_url=str(entry.source_url),
        source_version=entry.source_version,
        storage_key=staged.storage_key,
        sha256=sha,
        size_bytes=staged.info.size_bytes,
        published_at=entry.published_at,
        effective_from=entry.effective_from,
        effective_to=entry.effective_to,
        status=DocumentStatus.QUEUED.value,
        page_count=staged.info.page_count,
    )
    session.add(document)
    await session.commit()
    return document, True


def load_manifest(manifest_path: Path) -> Manifest:
    """Parse and validate a corpus manifest."""
    return Manifest.model_validate(tomllib.loads(manifest_path.read_text(encoding="utf-8")))


async def ingest_manifest(manifest: Manifest, raw_dir: Path, *, inline: bool) -> None:
    """Register every manifest entry and ingest it (inline or via the queue)."""
    runtime = get_runtime()
    queue = None if inline else CeleryJobQueue(str(runtime.settings.redis_url))
    for entry in manifest.document:
        async with runtime.session_for(None) as session:
            document, created = await _register(session, runtime, entry, raw_dir)
            state = "new " if created else "seen"
            print(f"{state} {document.id} {entry.file} ({document.page_count} pages)")  # noqa: T201
            if document.status == DocumentStatus.READY.value:
                continue
            if inline:
                status = DocumentStatus.PROCESSING
                while status == DocumentStatus.PROCESSING:
                    status = await ingest_document(
                        session,
                        runtime.store,
                        document.id,
                        options=runtime.options,
                        layout=runtime.layout(),
                    )
                print(f"     -> {status.value}")  # noqa: T201
            elif queue is not None:
                await queue.enqueue_ingest(document.id, None)


async def index_corpus(*, rebuild: bool) -> None:
    """Chunk and embed every parsed public document in this process, smallest first."""
    runtime = get_runtime()
    async with runtime.session_for(None) as session:
        stmt = (
            select(Document.id, Document.title)
            .where(
                Document.tenant_id.is_(None),
                Document.status == DocumentStatus.READY.value,
                Document.kind != DocumentKind.JUDGMENT.value,
            )
            .order_by(Document.page_count)
        )
        documents = (await session.execute(stmt)).all()
        for document_id, title in documents:
            started, status, fresh = time.monotonic(), IndexStatus.PARTIAL, rebuild
            while status == IndexStatus.PARTIAL:
                status = await index_document(
                    session,
                    runtime.embedder(),
                    document_id,
                    options=runtime.index_options,
                    rebuild=fresh,
                )
                fresh = False
            print(f"{status.value} {title} ({time.monotonic() - started:.0f}s)")  # noqa: T201
        await apply_versions(session)


async def read_corpus_tables(title: str | None) -> None:
    """Read the tables of parsed public documents again (run ``index --rebuild`` afterwards)."""
    runtime = get_runtime()
    async with runtime.session_for(None) as session:
        stmt = select(Document.id, Document.title).where(Document.tenant_id.is_(None))
        if title:
            stmt = stmt.where(Document.title.startswith(title, autoescape=True))
        for document_id, name in (await session.execute(stmt.order_by(Document.title))).all():
            started = time.monotonic()
            found = await refresh_tables(session, runtime.store, document_id)
            print(f"{found} tables {name} ({time.monotonic() - started:.0f}s)", flush=True)  # noqa: T201


async def version_corpus(manifest: Manifest) -> None:
    """Copy effective dates from the manifest, then set tax years and amendment links."""
    runtime = get_runtime()
    async with runtime.session_for(None) as session:
        for entry in manifest.document:
            await session.execute(
                update(Document)
                .where(Document.tenant_id.is_(None), Document.title == entry.title)
                .values(effective_from=entry.effective_from)
            )
        marked = await apply_versions(session)
        stmt = select(Document).where(Document.tenant_id.is_(None)).order_by(Document.title)
        for document in await session.scalars(stmt):
            period = f"{document.effective_from} to {document.effective_to or 'now'}"
            count = marked.get(document.id, 0)
            print(f"{period} | {document.title} | {count} passages amended later")  # noqa: T201


async def search_corpus(query: str, *, limit: int) -> None:
    """Print the best passages in force for the tax year the question is about."""
    runtime = get_runtime()
    embedder = runtime.embedder()
    choice = choose_tax_year(query, today=datetime.now(_PAKISTAN).date())
    print(f"tax year {choice.year}{' (assumed)' if choice.assumed else ''}")  # noqa: T201
    async with runtime.session_for(None) as session:
        hits = await hybrid_search(
            session,
            query,
            embedder.embed([query])[0],
            model_id=embedder.model_id,
            limit=limit,
            scope=SearchScope(tax_year=choice.year),
        )
        notes = {n.chunk_id: n for n in await amendment_notes(session, hits)}
    for rank, hit in enumerate(hits, start=1):
        crumb, _, body = hit.text.partition("\n")
        print(f"{rank}. p.{hit.page_start} {crumb} [{hit.source_version}]\n   {body[:200]}")  # noqa: T201
        if note := notes.get(hit.chunk_id):
            print(f"   changed by {note.act_title} from tax year {note.from_tax_year}")  # noqa: T201


async def ask(question: str) -> None:
    """Print a checked answer with its sources, or the refusal."""
    runtime = get_runtime()
    async with runtime.session_for(None) as session:
        answer = await answer_question(
            session,
            question,
            runtime.models(),
            today=datetime.now(_PAKISTAN).date(),
            options=AnswerOptions.from_settings(runtime.settings),
        )
        cited = {n for claim in answer.claims for n in claim.citations}
        notes = await amendment_notes(session, [answer.sources[n - 1] for n in sorted(cited)])
    print(f"tax year {answer.tax_year}{' (assumed)' if answer.tax_year_assumed else ''}")  # noqa: T201
    if answer.needs:
        print(f"needs a fact: {answer.needs.question} ({answer.needs.why})")  # noqa: T201
    if answer.refusal:
        print(f"no answer ({answer.refusal.value}): {answer.clarifying_question}")  # noqa: T201
    for claim in answer.claims:
        print(f"- {claim.text} {list(claim.citations)} ({claim.verdict.value})")  # noqa: T201
        if claim.condition:
            print(f"  condition in the law: {claim.condition}")  # noqa: T201
    for claim in answer.removed:
        print(f"  removed: {claim.text} ({claim.reason})")  # noqa: T201
    for n in sorted(cited):
        source = answer.sources[n - 1]
        crumb = source.text.partition("\n")[0]
        print(f"[{n}] p.{source.page_start} {crumb} [{source.source_version}]")  # noqa: T201
    for note in notes:
        print(f"changed by {note.act_title} from tax year {note.from_tax_year}")  # noqa: T201
    print("General information only. Not legal or tax advice.")  # noqa: T201


def main() -> None:
    """Entry point for ``kaghaz-corpus``."""
    parser = argparse.ArgumentParser(prog="kaghaz-corpus")
    sub = parser.add_subparsers(dest="command", required=True)
    ingest = sub.add_parser("ingest", help="register and ingest PDFs listed in a manifest")
    ingest.add_argument("--manifest", type=Path, default=Path("data/corpus.toml"))
    ingest.add_argument(
        "--inline", action="store_true", help="ingest in this process, not the queue"
    )
    index = sub.add_parser("index", help="chunk and embed every ingested public document")
    index.add_argument("--rebuild", action="store_true", help="drop existing chunks first")
    tables = sub.add_parser("tables", help="read the tables of parsed documents again")
    tables.add_argument("--title", help="only documents whose title starts with this")
    versions = sub.add_parser("versions", help="set tax years and link amendments")
    versions.add_argument("--manifest", type=Path, default=Path("data/corpus.toml"))
    search = sub.add_parser("search", help="hybrid search in the law of the year asked about")
    search.add_argument("query")
    search.add_argument("--limit", type=int, default=5)
    question = sub.add_parser("ask", help="answer a question with checked citations")
    question.add_argument("question")
    judgments = sub.add_parser("judgments", help="clean, store and index published judgments")
    judgments.add_argument("--manifest", type=Path, default=Path("data/judgments.toml"))
    judgments.add_argument("--rebuild", action="store_true", help="split and read them again")
    judgments.add_argument("--part", default="1/1", help="2/3: the second of three equal parts")
    package = sub.add_parser("export", help="write the law package that newcomers download")
    package.add_argument("target", type=Path)
    args = parser.parse_args()
    if args.command == "export":
        export(args.target)
        return
    configure_logging(get_settings().log_level, json=False)
    loop = get_runtime().loop
    if args.command == "index":
        loop.run_until_complete(index_corpus(rebuild=args.rebuild))
    elif args.command == "tables":
        loop.run_until_complete(read_corpus_tables(args.title))
    elif args.command == "versions":
        loop.run_until_complete(version_corpus(load_manifest(args.manifest)))
    elif args.command == "judgments":
        part, _, parts = args.part.partition("/")
        entries = load_judgments(args.manifest)[int(part) - 1 :: int(parts)]
        raw = args.manifest.parent / "raw" / "judgments"
        loop.run_until_complete(publish_judgments(entries, raw, rebuild=args.rebuild))
    elif args.command == "ask":
        loop.run_until_complete(ask(args.question))
    elif args.command == "search":
        loop.run_until_complete(search_corpus(args.query, limit=args.limit))
    else:
        manifest = load_manifest(args.manifest)
        raw_dir = args.manifest.parent / "raw"
        loop.run_until_complete(ingest_manifest(manifest, raw_dir, inline=args.inline))
