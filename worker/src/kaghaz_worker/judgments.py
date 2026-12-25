"""Publish court judgments from FBR's website: clean, store, parse and index them.

The file from the website is only read here. What is stored, shown and searched is the cleaned
copy (see ``kaghaz.ingest.redact``).
"""

import re
import tempfile
import time
import tomllib
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import CaseTopic, Court, DocumentKind, DocumentStatus
from kaghaz.db.models import Document, Judgment
from kaghaz.ingest.embed import IndexStatus
from kaghaz.ingest.intake import StagedPdf, stage_file
from kaghaz.ingest.judgments import index_judgment
from kaghaz.ingest.pipeline import ingest_document
from kaghaz.ingest.redact import CleanOptions, HiddenArea, clean_copy
from kaghaz_worker.runtime import WorkerRuntime, get_runtime

_PAKISTAN = ZoneInfo("Asia/Karachi")
_PAGES = re.compile(r"^\d{1,3}(?:-\d{1,3})?(?:, ?\d{1,3}(?:-\d{1,3})?)*$")


class JudgmentEntry(BaseModel):
    """One published judgment, with the facts a person read from its pages."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    file: str = Field(pattern=r"^[A-Za-z0-9._-]+\.pdf$")
    title: str = Field(min_length=3, max_length=300)
    court: Court
    case_no: str = Field(min_length=3, max_length=80)
    decided_on: date | None = None  # empty when the file does not say
    pages: str  # the court's own words, for example "2-12"
    topics: list[CaseTopic] = Field(min_length=1, max_length=4)
    note: str | None = Field(default=None, max_length=300)
    hide: list[tuple[int, float, float, float, float]] = []  # page, x0, y0, x1, y1
    source_url: HttpUrl

    @field_validator("pages")
    @classmethod
    def _is_a_page_list(cls, value: str) -> str:
        if not _PAGES.match(value):
            raise ValueError("pages must look like 2-12 or 1, 6-10")
        return value

    @property
    def kept_pages(self) -> list[int]:
        """Every page number in ``pages``."""
        kept: set[int] = set()
        for part in self.pages.split(","):
            first, _, last = part.strip().partition("-")
            kept.update(range(int(first), int(last or first) + 1))
        return sorted(kept)


class JudgmentManifest(BaseModel):
    """The list of published judgments."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    judgment: list[JudgmentEntry]


def load_judgments(path: Path) -> list[JudgmentEntry]:
    """Parse and validate ``data/judgments.toml``."""
    return JudgmentManifest.model_validate(tomllib.loads(path.read_text(encoding="utf-8"))).judgment


async def publish_judgments(
    entries: list[JudgmentEntry], folder: Path, *, rebuild: bool = False
) -> None:
    """Clean, store, parse and index every entry in this process. Safe to run again."""
    runtime = get_runtime()
    today = datetime.now(_PAKISTAN).date()
    async with runtime.session_for(None) as session:
        for entry in entries:
            started = time.monotonic()
            document = await _find(session, entry)
            if document is None:
                document = await _store(session, runtime, entry, folder)
            document_id = document.id
            await _set_facts(session, document, entry)
            status = DocumentStatus(document.status)
            while status in {DocumentStatus.QUEUED, DocumentStatus.PROCESSING}:
                status = await ingest_document(
                    session, runtime.store, document_id, options=runtime.options, layout=None
                )
            indexed, fresh = IndexStatus.PARTIAL, rebuild
            while indexed == IndexStatus.PARTIAL:
                indexed = await index_judgment(
                    session,
                    runtime.embedder(),
                    document_id,
                    options=runtime.index_options,
                    today=today,
                    rebuild=fresh,
                )
                fresh = False
            took = time.monotonic() - started
            print(f"{status.value} {indexed.value} {entry.title} ({took:.0f}s)", flush=True)  # noqa: T201


async def _find(session: AsyncSession, entry: JudgmentEntry) -> Document | None:
    stmt = select(Document).where(
        Document.tenant_id.is_(None),
        Document.kind == DocumentKind.JUDGMENT.value,
        Document.source_url == str(entry.source_url),
    )
    return (await session.scalars(stmt)).first()


async def _store(
    session: AsyncSession, runtime: WorkerRuntime, entry: JudgmentEntry, folder: Path
) -> Document:
    staged = _clean_and_stage(runtime, entry, folder)
    document = Document(
        tenant_id=None,
        kind=DocumentKind.JUDGMENT.value,
        title=entry.title,
        language="en",
        source_url=str(entry.source_url),
        storage_key=staged.storage_key,
        sha256=bytes.fromhex(staged.info.sha256_hex),
        size_bytes=staged.info.size_bytes,
        published_at=entry.decided_on,
        status=DocumentStatus.QUEUED.value,
        page_count=staged.info.page_count,
    )
    session.add(document)
    await session.commit()
    return document


def _clean_and_stage(runtime: WorkerRuntime, entry: JudgmentEntry, folder: Path) -> StagedPdf:
    settings = runtime.settings
    options = CleanOptions(
        ocr_dpi=settings.ocr_dpi, ocr_languages="eng", ocr_min_chars=settings.ocr_min_chars
    )
    areas = [HiddenArea(page=int(p), bbox=(x0, y0, x1, y1)) for p, x0, y0, x1, y1 in entry.hide]
    with tempfile.TemporaryDirectory() as scratch:
        cleaned = Path(scratch) / "clean.pdf"
        report = clean_copy(
            folder / entry.file, cleaned, keep=entry.kept_pages, areas=areas, options=options
        )
        print(  # noqa: T201
            f"     {entry.file}: {report.pages_left_out} pages left out,"
            f" {report.areas_hidden} places hidden"
        )
        return stage_file(
            runtime.store,
            cleaned,
            tenant_id=None,
            max_bytes=settings.corpus_max_mb * 1_048_576,
            max_pages=settings.corpus_max_pages,
        )


async def _set_facts(session: AsyncSession, document: Document, entry: JudgmentEntry) -> None:
    """Write what the manifest says; the sections are read from the text later."""
    stmt = select(Judgment).where(Judgment.document_id == document.id)
    judgment = (await session.scalars(stmt)).first()
    if judgment is None:
        judgment = Judgment(document_id=document.id, tenant_id=None)
        session.add(judgment)
    judgment.court, judgment.case_no = entry.court.value, entry.case_no
    judgment.decided_on, judgment.note = entry.decided_on, entry.note
    judgment.topics = [topic.value for topic in entry.topics]
    judgment.pages, judgment.checked = entry.kept_pages, True
    document.title, document.published_at = entry.title, entry.decided_on
    await session.commit()
