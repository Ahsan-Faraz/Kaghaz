"""Ingestion of one document: parse every page (OCR only scanned pages), layout, persist.

Stages: text layer + bboxes, OCR, Docling layout, pages/lines persisted with progress. An upload
is then scanned for planted instructions, and becomes ready only if none are found.

Runs in the worker. The session passed in must already be scoped to the document's owner
(tenant session, or the kaghaz_ingest role for the public corpus).
"""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from uuid import UUID

import pymupdf
import structlog
from sqlalchemy import delete, insert, select, update
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import DocumentStatus
from kaghaz.db.models import Document, Page, PageLine
from kaghaz.ingest.hold import scan_upload
from kaghaz.ingest.layout import LayoutAnalyzer
from kaghaz.ingest.ocr import OcrUnavailableError, ocr_page
from kaghaz.ingest.parse import extract_lines, merge_ocr_lines, scanned_regions
from kaghaz.ingest.tables import extract_tables
from kaghaz.ingest.types import LayoutBlock, PageTable, ParsedPage
from kaghaz.storage.files import FileStore

log = structlog.get_logger(__name__)
_TESSERACT_LANGS = {"en": "eng", "ur": "urd"}
_COMMIT_EVERY = 10  # pages; also the progress granularity


@dataclass(frozen=True, slots=True)
class IngestOptions:
    """Tunables (from Settings)."""

    ocr_dpi: int
    ocr_languages: str
    ocr_min_chars: int
    pages_per_run: int = 50  # bounds one task's run time; the task re-queues itself for the rest

    def ocr_languages_for(self, language: str | None) -> str:
        """Tesseract languages for a document; unknown language uses the configured default.

        A single-language model matters: on illegible scans, ``eng+urd`` invents Urdu-script
        text inside English documents (DECISIONS.md D-024).
        """
        return _TESSERACT_LANGS.get(language or "", self.ocr_languages)


class PermanentIngestError(Exception):
    """Retrying will not help; the document is marked failed with ``code``."""

    def __init__(self, code: str) -> None:
        """Carry a short machine-readable error code (stored on the document)."""
        super().__init__(code)
        self.code = code


async def ingest_document(
    session: AsyncSession,
    store: FileStore,
    document_id: UUID,
    *,
    options: IngestOptions,
    layout: LayoutAnalyzer | None,
) -> DocumentStatus:
    """Process the next slice (``options.pages_per_run`` pages) of a document.

    Resumable and idempotent: a document already ``processing`` continues after its last
    committed page; any other state starts from page 1. Returns ``PROCESSING`` while pages
    remain (the caller runs it again), otherwise the final status.

    Transient database errors propagate (the task retries). Permanent errors mark the
    document ``failed`` and are not re-raised.
    """
    document = await session.get(Document, document_id)
    if document is None:
        log.warning("ingest_document_not_visible", document_id=str(document_id))
        return DocumentStatus.FAILED
    if document.status in {DocumentStatus.READY, DocumentStatus.QUARANTINED}:
        return DocumentStatus(document.status)

    done = document.pages_processed if document.status == DocumentStatus.PROCESSING else 0
    await _set_status(session, document_id, DocumentStatus.PROCESSING, pages_processed=done)
    await session.execute(
        delete(PageLine).where(PageLine.document_id == document_id, PageLine.page_no > done)
    )
    await session.execute(delete(Page).where(Page.document_id == document_id, Page.page_no > done))
    await session.commit()

    last = min(done + options.pages_per_run, document.page_count)
    try:
        await _process_pages(
            session, store, document, pages=(done + 1, last), options=options, layout=layout
        )
    except PermanentIngestError as exc:
        await session.rollback()
        await _set_status(session, document_id, DocumentStatus.FAILED, error_code=exc.code)
        await session.commit()
        log.warning("ingest_failed", document_id=str(document_id), code=exc.code)
        return DocumentStatus.FAILED
    except OperationalError, DBAPIError:
        await session.rollback()
        raise

    if last < document.page_count:
        log.info("ingest_progress", document_id=str(document_id), pages_processed=last)
        return DocumentStatus.PROCESSING
    if document.tenant_id is not None and not await scan_upload(session, store, document):
        await session.commit()
        return DocumentStatus.QUARANTINED
    await _set_status(session, document_id, DocumentStatus.READY, error_code=None)
    await session.commit()
    log.info("ingest_ready", document_id=str(document_id), pages=document.page_count)
    return DocumentStatus.READY


async def _process_pages(  # reason: keyword-only plumbing
    session: AsyncSession,
    store: FileStore,
    document: Document,
    *,
    pages: tuple[int, int],
    options: IngestOptions,
    layout: LayoutAnalyzer | None,
) -> None:
    """Parse pages ``first..last`` (1-based, inclusive), committing every few pages."""
    first, last = pages
    options = replace(options, ocr_languages=options.ocr_languages_for(document.language))
    path = store.path(document.storage_key)
    layout_by_page = _run_layout(layout, path, pages)
    try:
        pdf = pymupdf.open(path, filetype="pdf")
    except (pymupdf.FileDataError, RuntimeError) as exc:
        raise PermanentIngestError("unreadable_pdf") from exc

    with pdf:
        batch: list[ParsedPage] = []
        for index in range(first, last + 1):
            page = pdf.load_page(index - 1)
            batch.append(_parse_page(page, index, options, layout_by_page.get(index, [])))
            if len(batch) == _COMMIT_EVERY or index == last:
                await _persist(session, document, batch)
                await _set_status(
                    session, document.id, DocumentStatus.PROCESSING, pages_processed=index
                )
                await session.commit()
                batch = []


def _parse_page(
    page: pymupdf.Page, page_no: int, options: IngestOptions, layout: list[LayoutBlock]
) -> ParsedPage:
    lines = extract_lines(page)
    regions = scanned_regions(page, lines, min_chars=options.ocr_min_chars)
    ocr_used = bool(regions)
    if ocr_used:
        try:
            ocr_lines = ocr_page(page, dpi=options.ocr_dpi, languages=options.ocr_languages)
        except OcrUnavailableError as exc:
            raise PermanentIngestError("ocr_unavailable") from exc
        lines = merge_ocr_lines(lines, ocr_lines, regions)
    return ParsedPage(
        page_no=page_no,
        width=round(page.rect.width, 2),
        height=round(page.rect.height, 2),
        ocr_used=ocr_used,
        lines=lines,
        layout=layout,
        tables=[] if ocr_used else extract_tables(page),
    )


def _run_layout(
    layout: LayoutAnalyzer | None, path: Path, pages: tuple[int, int]
) -> dict[int, list[LayoutBlock]]:
    """Layout is an enrichment: a failure is logged and ingestion continues without it."""
    if layout is None:
        return {}
    try:
        return layout.analyse(path, pages=pages)
    except Exception:  # reason: third-party model failure must not lose the text
        log.warning("layout_analysis_failed", exc_info=True)
        return {}


async def _persist(session: AsyncSession, document: Document, pages: Sequence[ParsedPage]) -> None:
    owner: dict[str, object] = {"document_id": document.id, "tenant_id": document.tenant_id}
    await session.execute(
        insert(Page),
        [
            owner
            | {
                "page_no": p.page_no,
                "width": p.width,
                "height": p.height,
                "ocr_used": p.ocr_used,
                "layout": p.layout,
                "tables": p.tables,
            }
            for p in pages
        ],
    )
    rows: list[dict[str, object]] = [
        owner
        | {
            "page_no": p.page_no,
            "line_no": n,
            "text": line.text,
            "bbox": list(line.bbox),
            "font_size": line.font_size,
            "is_bold": line.is_bold,
            "source": line.source.value,
            "confidence": line.confidence,
        }
        for p in pages
        for n, line in enumerate(p.lines, start=1)
    ]
    if rows:
        await session.execute(insert(PageLine), rows)


async def _set_status(
    session: AsyncSession, document_id: UUID, status: DocumentStatus, **fields: object
) -> None:
    await session.execute(
        update(Document).where(Document.id == document_id).values(status=status.value, **fields)
    )


async def refresh_tables(session: AsyncSession, store: FileStore, document_id: UUID) -> int:
    """Read the tables of an already ingested document again; returns how many were found.

    For documents ingested before tables were stored, or after a change to the table reader.
    Rebuild the document's chunks afterwards.
    """
    document = await session.get(Document, document_id)
    if document is None or document.status != DocumentStatus.READY:
        return 0
    stmt = select(Page.id, Page.page_no).where(
        Page.document_id == document_id, Page.ocr_used.is_(False)
    )
    pages = (await session.execute(stmt)).all()
    path = store.path(document.storage_key)
    await session.commit()  # reading takes minutes: do not hold a transaction
    found = await asyncio.to_thread(_read_tables, path, [row.page_no for row in pages])
    for row in pages:
        tables = found.get(row.page_no, [])
        await session.execute(update(Page).where(Page.id == row.id).values(tables=tables))
    await session.commit()
    return sum(map(len, found.values()))


def _read_tables(path: Path, page_numbers: Sequence[int]) -> dict[int, list[PageTable]]:
    with pymupdf.open(path, filetype="pdf") as pdf:
        return {n: extract_tables(pdf.load_page(n - 1)) for n in page_numbers}


async def documents_needing_work(session: AsyncSession) -> list[UUID]:
    """Ids of visible documents stuck in queued/processing (for requeue tooling)."""
    stmt = select(Document.id).where(
        Document.status.in_([DocumentStatus.QUEUED.value, DocumentStatus.PROCESSING.value])
    )
    return list((await session.scalars(stmt)).all())
