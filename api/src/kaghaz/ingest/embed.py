"""Index one parsed document: chunk it, then embed the chunks in resumable batches.

Chunks are committed first without vectors, then filled in batch by batch, so an interrupted
run continues where it stopped instead of embedding everything again.
"""

import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from typing import cast
from uuid import UUID

import structlog
from sqlalchemy import bindparam, delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import DocumentKind, DocumentStatus
from kaghaz.core.types import TaxYear
from kaghaz.db.models import Chunk, Document, Page, PageLine
from kaghaz.ingest.chunk import Chunk as ChunkData
from kaghaz.ingest.chunk import ChunkOptions, DocumentInfo, chunk_document
from kaghaz.ingest.clean import SourceLine, body_rows
from kaghaz.ingest.tables import write_tables
from kaghaz.ingest.types import PageTable
from kaghaz.ml.embedder import Embedder

log = structlog.get_logger(__name__)
_INSERT_BATCH = 200


class IndexStatus(StrEnum):
    """Outcome of one indexing run."""

    INDEXED = "indexed"
    PARTIAL = "partial"  # more chunks to embed: run again
    SKIPPED = "skipped"  # not visible, not parsed yet, or not published law


@dataclass(frozen=True, slots=True)
class IndexOptions:
    """Tunables (from Settings)."""

    batch_size: int = 16
    batches_per_run: int = 20  # bounds one task's run time; the task re-queues itself
    min_ocr_confidence: float = 0.6
    chunking: ChunkOptions = field(default_factory=ChunkOptions)


async def index_document(
    session: AsyncSession,
    embedder: Embedder,
    document_id: UUID,
    *,
    options: IndexOptions,
    rebuild: bool = False,
) -> IndexStatus:
    """Chunk (once) and embed the next batches of a document.

    Args:
        session: Session scoped to the document's owner.
        embedder: Loaded embedding model.
        document_id: Document to index; it must be ``ready``.
        options: Batch sizes and chunking limits.
        rebuild: Replace the chunks (after a change to the chunker). Run ``apply_versions``
            afterwards to restore the tax years.

    Returns:
        ``PARTIAL`` while chunks remain to be embedded, else ``INDEXED`` or ``SKIPPED``.
    """
    document = await session.get(Document, document_id)
    if document is None or document.status != DocumentStatus.READY:
        return IndexStatus.SKIPPED
    if document.tenant_id is not None or document.kind == DocumentKind.JUDGMENT:
        # Only published law may be quoted as law. Judgments have an index of their own.
        log.info("index_skipped_not_law", document_id=str(document_id))
        return IndexStatus.SKIPPED

    if rebuild or not await _has_chunks(session, document_id):
        await _replace_chunks(session, embedder, document, options)
        await session.commit()

    for _ in range(options.batches_per_run):
        if not await _embed_batch(session, embedder, document_id, options.batch_size):
            await _set_indexed(session, document_id, done=True)
            await session.commit()
            log.info("index_ready", document_id=str(document_id))
            return IndexStatus.INDEXED
        await session.commit()
    return IndexStatus.PARTIAL


async def _has_chunks(session: AsyncSession, document_id: UUID) -> bool:
    stmt = select(Chunk.id).where(Chunk.document_id == document_id).limit(1)
    return (await session.scalar(stmt)) is not None


async def _set_indexed(session: AsyncSession, document_id: UUID, *, done: bool) -> None:
    await session.execute(
        update(Document)
        .where(Document.id == document_id)
        .values(indexed_at=func.now() if done else None)
    )


async def _replace_chunks(
    session: AsyncSession, embedder: Embedder, document: Document, options: IndexOptions
) -> None:
    lines = await load_lines(session, document.id)
    tables = await _load_tables(session, document.id)
    info = DocumentInfo(title=document.title, kind=document.kind)
    chunks = await asyncio.to_thread(_build_chunks, lines, tables, info, embedder, options)
    known = await _known_vectors(session, [c.text for c in chunks], embedder.model_id)
    await session.execute(delete(Chunk).where(Chunk.document_id == document.id))
    await _set_indexed(session, document.id, done=False)
    rows = [
        _to_row(document, number, chunk)
        | {
            "embedding": known.get(chunk.text),
            "embedding_model": embedder.model_id if chunk.text in known else None,
        }
        for number, chunk in enumerate(chunks, start=1)
    ]
    for start in range(0, len(rows), _INSERT_BATCH):
        await session.execute(insert(Chunk), rows[start : start + _INSERT_BATCH])
    log.info("chunks_created", document_id=str(document.id), chunks=len(rows), reused=len(known))


async def _known_vectors(
    session: AsyncSession, texts: Sequence[str], model_id: str
) -> dict[str, list[float]]:
    """Vectors already computed for these exact texts, in any edition of the public law.

    The same text and model give the same vector, and most sections do not change from one
    edition to the next. Only public rows are read, so nothing crosses from a tenant.
    """
    stmt = select(Chunk.text, Chunk.embedding).where(
        Chunk.tenant_id.is_(None), Chunk.embedding_model == model_id, Chunk.text.in_(texts)
    )
    return {row.text: row.embedding for row in await session.execute(stmt)}


def _build_chunks(
    lines: Sequence[SourceLine],
    tables: Mapping[int, Sequence[PageTable]],
    info: DocumentInfo,
    embedder: Embedder,
    options: IndexOptions,
) -> list[ChunkData]:
    rows = write_tables(body_rows(lines, min_confidence=options.min_ocr_confidence), tables)
    return chunk_document(rows, info, count_tokens=embedder.count_tokens, options=options.chunking)


async def _load_tables(session: AsyncSession, document_id: UUID) -> dict[int, list[PageTable]]:
    stmt = select(Page.page_no, Page.tables).where(
        Page.document_id == document_id, Page.tables != []
    )
    return {
        row.page_no: [cast("PageTable", table) for table in row.tables]
        for row in await session.execute(stmt)
    }


async def load_lines(session: AsyncSession, document_id: UUID) -> list[SourceLine]:
    """The printed lines of a document, in reading order."""
    stmt = (
        select(
            PageLine.page_no,
            PageLine.text,
            PageLine.bbox,
            PageLine.font_size,
            PageLine.is_bold,
            PageLine.confidence,
            Page.height,
        )
        .join(Page, (Page.document_id == PageLine.document_id) & (Page.page_no == PageLine.page_no))
        .where(PageLine.document_id == document_id)
        .order_by(PageLine.page_no, PageLine.line_no)
    )
    return [
        SourceLine(
            page_no=row.page_no,
            text=row.text,
            bbox=(row.bbox[0], row.bbox[1], row.bbox[2], row.bbox[3]),
            font_size=row.font_size,
            is_bold=row.is_bold,
            confidence=row.confidence,
            page_height=row.height,
        )
        for row in await session.execute(stmt)
    ]


def _to_row(document: Document, number: int, chunk: ChunkData) -> dict[str, object]:
    return {
        "document_id": document.id,
        "tenant_id": document.tenant_id,
        "chunk_no": number,
        "page_start": chunk.page_start,
        "page_end": chunk.page_end,
        "bboxes": chunk.boxes,
        "hierarchy": chunk.hierarchy,
        "text": chunk.text,
        "effective_from": document.effective_from,
        "effective_to": document.effective_to,
        "tax_year_from": _tax_year(document.effective_from),
        "tax_year_to": _tax_year(document.effective_to),
        "source_version": document.source_version,
        "token_count": chunk.token_count,
    }


def _tax_year(day: date | None) -> int | None:
    return TaxYear.containing(day).value if day else None


async def _embed_batch(
    session: AsyncSession, embedder: Embedder, document_id: UUID, size: int
) -> int:
    """Embed the next chunks that have no vector; returns how many were done.

    Shortest first: similar lengths share a batch, so little time is wasted on padding.
    """
    stmt = (
        select(Chunk.id, Chunk.text)
        .where(Chunk.document_id == document_id, Chunk.embedding.is_(None))
        .order_by(Chunk.token_count, Chunk.chunk_no)
        .limit(size)
    )
    batch = (await session.execute(stmt)).all()
    if not batch:
        return 0
    vectors = await asyncio.to_thread(embedder.embed, [row.text for row in batch])
    table = Chunk.__table__
    await session.execute(
        update(table)  # type: ignore[arg-type]  # reason: Core table for executemany
        .where(table.c.id == bindparam("chunk_id"))
        .values(embedding=bindparam("vector"), embedding_model=bindparam("model")),
        [
            {"chunk_id": row.id, "vector": vector, "model": embedder.model_id}
            for row, vector in zip(batch, vectors, strict=True)
        ],
    )
    return len(batch)
