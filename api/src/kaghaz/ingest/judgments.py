"""Index one parsed judgment: read its facts, split it, mask a firm's own file, embed it.

The passages are stored first without vectors and filled in batch by batch, as for the law, so an
interrupted run continues where it stopped.
"""

import asyncio
from collections.abc import Sequence
from dataclasses import asdict
from datetime import date
from uuid import UUID

import structlog
from sqlalchemy import bindparam, delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import DocumentKind, DocumentStatus
from kaghaz.db.models import Document, Judgment, JudgmentPassage
from kaghaz.ingest.case_facts import CaseFacts, read_case_facts
from kaghaz.ingest.case_passages import CasePassage, on_pages, split_judgment
from kaghaz.ingest.clean import SourceLine, printed_rows
from kaghaz.ingest.embed import IndexOptions, IndexStatus, load_lines
from kaghaz.ml.embedder import Embedder
from kaghaz.privacy.names import NameModel
from kaghaz.privacy.pii import mask_document

log = structlog.get_logger(__name__)
# Between passages while they are masked together. Not a space, so no name or number is read
# across it.
_BREAK = "\n\u241e\n"


class MaskingError(RuntimeError):
    """The masked text could not be split back into its passages: nothing may be stored."""


def facts_in(lines: Sequence[SourceLine], pages: Sequence[int] | None, *, today: date) -> CaseFacts:
    """Read the facts from every printed line of the given pages (all pages if None).

    Headers and footers are kept: the case number or the day of the decision is often only there.
    """
    kept = [line.text for line in lines if pages is None or line.page_no in pages]
    return read_case_facts(kept, today=today)


async def index_judgment(
    session: AsyncSession,
    embedder: Embedder,
    document_id: UUID,
    *,
    options: IndexOptions,
    today: date,
    names: NameModel | None = None,
    rebuild: bool = False,
) -> IndexStatus:
    """Prepare (once) and embed the next passages of a judgment.

    Args:
        session: Session scoped to the document's owner.
        embedder: Loaded search model.
        document_id: A judgment that is ``ready``: a held upload is never read.
        options: Batch sizes and passage limits.
        today: Dates after this are misread.
        names: Finds people's names. Required for a firm's own file.
        rebuild: Split and read the judgment again.

    Returns:
        ``PARTIAL`` while passages remain to be embedded, else ``INDEXED`` or ``SKIPPED``.

    Raises:
        ValueError: A firm's file was given without a name model.
    """
    document = await session.get(Document, document_id)
    if (
        document is None
        or document.status != DocumentStatus.READY
        or document.kind != DocumentKind.JUDGMENT
    ):
        return IndexStatus.SKIPPED
    if document.tenant_id is not None and names is None:
        raise ValueError("a firm's case file is only indexed with a name model")

    if rebuild or not await _is_prepared(session, document_id):
        await _prepare(session, embedder, document, options=options, names=names, today=today)
        await session.commit()

    for _ in range(options.batches_per_run):
        if not await _embed_batch(session, embedder, document_id, options.batch_size):
            await session.execute(
                update(Document).where(Document.id == document_id).values(indexed_at=func.now())
            )
            await session.commit()
            log.info("judgment_indexed", document_id=str(document_id))
            return IndexStatus.INDEXED
        await session.commit()
    return IndexStatus.PARTIAL


async def _is_prepared(session: AsyncSession, document_id: UUID) -> bool:
    stmt = select(JudgmentPassage.id).where(JudgmentPassage.document_id == document_id).limit(1)
    return (await session.scalar(stmt)) is not None


async def _prepare(
    session: AsyncSession,
    embedder: Embedder,
    document: Document,
    *,
    options: IndexOptions,
    names: NameModel | None,
    today: date,
) -> None:
    lines = await load_lines(session, document.id)
    known = (
        await session.scalars(select(Judgment).where(Judgment.document_id == document.id))
    ).first()
    rows = on_pages(
        printed_rows(lines, min_confidence=options.min_ocr_confidence),
        known.pages if known else None,
    )
    passages = await asyncio.to_thread(
        split_judgment,
        rows,
        document.title,
        count_tokens=embedder.count_tokens,
        options=options.chunking,
    )
    masked: list[str] | None = None
    if document.tenant_id is not None:
        masked = await asyncio.to_thread(_mask, [p.text for p in passages], names)

    facts = facts_in(lines, known.pages if known else None, today=today)
    if known is None:
        known = Judgment(document_id=document.id, tenant_id=document.tenant_id)
        session.add(known)
    known.sections = [asdict(section) for section in facts.sections]
    if not known.checked:  # what a person entered stays
        known.court = facts.court.value if facts.court else None
        known.case_no, known.decided_on = facts.case_no, facts.decided_on
        known.topics = [topic.value for topic in facts.topics]

    await session.execute(delete(JudgmentPassage).where(JudgmentPassage.document_id == document.id))
    if passages:
        await session.execute(insert(JudgmentPassage), _to_rows(document, passages, masked))
    log.info("judgment_split", document_id=str(document.id), passages=len(passages))


def _mask(texts: list[str], names: NameModel | None) -> list[str]:
    """Mask all passages as one text, so a person has the same placeholder in each."""
    if not texts:
        return []
    parts = mask_document(_BREAK.join(texts), names).text.split(_BREAK)
    if len(parts) != len(texts):
        raise MaskingError(f"{len(texts)} passages became {len(parts)}")
    return parts


def _to_rows(
    document: Document, passages: list[CasePassage], masked: list[str] | None
) -> list[dict[str, object]]:
    return [
        {
            "document_id": document.id,
            "tenant_id": document.tenant_id,
            "passage_no": number,
            "paragraph": passage.paragraph,
            "page_start": passage.page_start,
            "page_end": passage.page_end,
            "bboxes": passage.boxes,
            "text": passage.text,
            "text_masked": masked[number - 1] if masked is not None else None,
            "token_count": passage.token_count,
        }
        for number, passage in enumerate(passages, start=1)
    ]


async def _embed_batch(
    session: AsyncSession, embedder: Embedder, document_id: UUID, size: int
) -> int:
    """Embed the next passages without a vector, masked text first; returns how many."""
    seen_by_model = func.coalesce(JudgmentPassage.text_masked, JudgmentPassage.text)
    stmt = (
        select(JudgmentPassage.id, seen_by_model.label("text"))
        .where(JudgmentPassage.document_id == document_id, JudgmentPassage.embedding.is_(None))
        .order_by(JudgmentPassage.token_count, JudgmentPassage.passage_no)
        .limit(size)
    )
    batch = (await session.execute(stmt)).all()
    if not batch:
        return 0
    vectors = await asyncio.to_thread(embedder.embed, [row.text for row in batch])
    table = JudgmentPassage.__table__
    await session.execute(
        update(table)  # type: ignore[arg-type]  # reason: Core table for executemany
        .where(table.c.id == bindparam("passage_id"))
        .values(embedding=bindparam("vector"), embedding_model=bindparam("model")),
        [
            {"passage_id": row.id, "vector": vector, "model": embedder.model_id}
            for row, vector in zip(batch, vectors, strict=True)
        ],
    )
    return len(batch)
