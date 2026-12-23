"""Chunk + embed + vector search against real pgvector, and chunk isolation between tenants."""

import hashlib
import uuid
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager

import pytest
from sqlalchemy import delete, func, insert, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.config import get_settings
from kaghaz.db.models import Chunk, Document, Page, PageLine
from kaghaz.db.rls import bind_tenant
from kaghaz.db.session import create_engine, create_sessionmaker
from kaghaz.ingest.embed import IndexOptions, IndexStatus, index_document
from kaghaz.rag.hybrid import hybrid_search
from kaghaz.rag.retrieve import keyword_search, section_search, vector_search
from kaghaz.rag.schemas import SearchScope

pytestmark = pytest.mark.integration

LAW = [
    "114. Return of income.— Every person whose income exceeds the limit shall furnish a return.",
    "127. Appeal to the Commissioner.— An appeal shall be preferred within thirty days of service.",
    "140. Offences and penalties.— Failure to furnish a statement attracts a penalty each day.",
]


class HashingEmbedder:
    """Deterministic bag-of-words vectors: shared words mean higher similarity."""

    model_id = "hashing-test"

    def __init__(self) -> None:
        self.embedded = 0

    def count_tokens(self, text: str) -> int:
        return len(text.split())

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.embedded += len(texts)
        return [self._one(t) for t in texts]

    def _one(self, value: str) -> list[float]:
        vector = [0.0] * 1024
        for word in value.lower().replace(".", " ").split():
            vector[int(hashlib.sha256(word.encode()).hexdigest(), 16) % 1024] += 1.0
        norm = sum(x * x for x in vector) ** 0.5 or 1.0
        return [x / norm for x in vector]


@asynccontextmanager
async def _session(tenant_id: str | None) -> AsyncIterator[AsyncSession]:
    settings = get_settings()
    url = settings.ingest_database_url if tenant_id is None else settings.database_url
    engine = create_engine(str(url), pool_size=1)
    try:
        async with create_sessionmaker(engine)() as session:
            if tenant_id is not None:
                bind_tenant(session, uuid.UUID(tenant_id))
            yield session
    finally:
        await engine.dispose()


async def _add_document(session: AsyncSession, tenant_id: str | None) -> uuid.UUID:
    tenant = uuid.UUID(tenant_id) if tenant_id else None
    document = Document(
        tenant_id=tenant,
        kind="law" if tenant is None else "notice",
        title="Synthetic Tax Ordinance, 2001",
        storage_key="unused",
        sha256=uuid.uuid4().bytes * 2,
        size_bytes=1,
        status="ready",
        page_count=1,
    )
    session.add(document)
    await session.flush()
    owner = {"document_id": document.id, "tenant_id": tenant, "page_no": 1}
    await session.execute(
        insert(Page), [owner | {"width": 595, "height": 842, "ocr_used": False, "layout": []}]
    )
    await session.execute(
        insert(PageLine),
        [
            owner
            | {
                "line_no": n,
                "text": value,
                "bbox": [72, 200 + n * 20, 500, 212 + n * 20],
                "font_size": 10,
                "is_bold": True,
                "source": "pdf",
            }
            for n, value in enumerate(LAW, start=1)
        ],
    )
    await session.commit()
    return document.id


@pytest.fixture
async def public_document(stack) -> AsyncIterator[uuid.UUID]:
    """A parsed public law, removed afterwards."""
    async with _session(None) as session:
        document_id = await _add_document(session, None)
        yield document_id
        await session.rollback()
        await session.execute(delete(Document).where(Document.id == document_id))
        await session.commit()


async def test_indexing_resumes_and_embeds_each_chunk_once(public_document) -> None:
    embedder = HashingEmbedder()
    options = IndexOptions(batch_size=1, batches_per_run=2)

    async with _session(None) as session:
        first = await index_document(session, embedder, public_document, options=options)
        second = await index_document(session, embedder, public_document, options=options)
        indexed_at = await session.scalar(
            select(Document.indexed_at).where(Document.id == public_document)
        )

    assert (first, second) == (IndexStatus.PARTIAL, IndexStatus.INDEXED)
    assert embedder.embedded == len(LAW)
    assert indexed_at is not None


async def test_rebuild_replaces_chunks_and_keeps_vectors_of_unchanged_text(
    public_document,
) -> None:
    embedder = HashingEmbedder()
    async with _session(None) as session:
        for rebuild in (False, True):
            await index_document(
                session,
                embedder,
                public_document,
                options=IndexOptions(),
                rebuild=rebuild,
            )
        count = await session.scalar(
            select(func.count()).where(Chunk.document_id == public_document)
        )

    assert count == len(LAW)
    assert embedder.embedded == len(LAW)


async def test_stored_table_is_indexed_row_by_row_with_its_headings(public_document) -> None:
    table = {
        "bbox": [70, 306, 510, 340],
        "texts": ["Income", "Rate of Tax", "Above Rs. 100", "3%"],
        "rows": [
            {"top": 306, "bottom": 323, "cells": [0, 1]},
            {"top": 323, "bottom": 340, "cells": [2, 3]},
        ],
    }
    line = {"font_size": 10, "is_bold": False, "source": "pdf", "page_no": 1, "tenant_id": None}
    async with _session(None) as session:
        await session.execute(
            update(Page).where(Page.document_id == public_document).values(tables=[table])
        )
        await session.execute(
            insert(PageLine),
            [
                line | {"document_id": public_document, "line_no": n, "text": text, "bbox": bbox}
                for n, text, bbox in (
                    (8, "Income Rate of Tax", [72, 309, 500, 320]),
                    (9, "Above Rs. 100 3%", [72, 326, 500, 337]),
                )
            ],
        )
        await session.commit()
        await index_document(session, HashingEmbedder(), public_document, options=IndexOptions())
        texts = await session.scalars(
            select(Chunk.text).where(Chunk.document_id == public_document)
        )

    assert "Income: Above Rs. 100; Rate of Tax: 3%." in "\n".join(texts)


async def test_new_edition_reuses_vectors_of_unchanged_sections(public_document) -> None:
    embedder = HashingEmbedder()
    async with _session(None) as session:
        await index_document(session, embedder, public_document, options=IndexOptions())
        edition = await _add_document(session, None)
        try:
            await session.execute(
                update(PageLine)
                .where(PageLine.document_id == edition, PageLine.line_no == 1)
                .values(text=LAW[0].replace("limit", "threshold"))
            )
            status = await index_document(session, embedder, edition, options=IndexOptions())
        finally:
            await session.rollback()
            await session.execute(delete(Document).where(Document.id == edition))
            await session.commit()

    assert status is IndexStatus.INDEXED
    assert embedder.embedded == len(LAW) + 1


async def test_tenant_searches_public_law_and_gets_the_right_section(
    public_document, make_account: Callable[..., object]
) -> None:
    embedder = HashingEmbedder()
    async with _session(None) as session:
        await index_document(session, embedder, public_document, options=IndexOptions())

    async with _session(make_account().tenant_id) as session:
        hits = await vector_search(
            session,
            embedder.embed(["appeal within thirty days"])[0],
            model_id=embedder.model_id,
            limit=2,
        )

    assert hits[0].hierarchy["section"] == "127"
    assert hits[0].score > hits[1].score


async def test_tenant_upload_is_not_indexed_before_masking_exists(
    make_account: Callable[..., object],
) -> None:
    account = make_account()
    async with _session(account.tenant_id) as session:
        document_id = await _add_document(session, account.tenant_id)
        status = await index_document(
            session, HashingEmbedder(), document_id, options=IndexOptions()
        )
        count = await session.scalar(select(func.count()).where(Chunk.document_id == document_id))

    assert status is IndexStatus.SKIPPED
    assert count == 0


def _chunk_values(document_id: uuid.UUID, tenant_id: str | None) -> dict[str, object]:
    return {
        "document_id": document_id,
        "tenant_id": uuid.UUID(tenant_id) if tenant_id else None,
        "chunk_no": 1,
        "page_start": 1,
        "page_end": 1,
        "bboxes": [],
        "hierarchy": {},
        "text": "synthetic private text",
        "token_count": 3,
    }


async def test_tenant_cannot_read_update_or_delete_another_tenants_chunks(
    make_account: Callable[..., object],
) -> None:
    owner, other = make_account("Owner Co"), make_account("Other Co")
    async with _session(owner.tenant_id) as session:
        document_id = await _add_document(session, owner.tenant_id)
        await session.execute(insert(Chunk).values(_chunk_values(document_id, owner.tenant_id)))
        await session.commit()

    async with _session(other.tenant_id) as session:
        visible = await session.scalar(select(func.count()).where(Chunk.document_id == document_id))
        changed = await session.execute(
            update(Chunk).where(Chunk.document_id == document_id).values(text="x")
        )
        removed = await session.execute(delete(Chunk).where(Chunk.document_id == document_id))

    assert (visible, changed.rowcount, removed.rowcount) == (0, 0, 0)


async def test_tenant_cannot_write_public_chunks(
    public_document, make_account: Callable[..., object]
) -> None:
    async with _session(make_account().tenant_id) as session:
        with pytest.raises(DBAPIError, match="row-level security"):
            await session.execute(insert(Chunk).values(_chunk_values(public_document, None)))


async def test_search_uses_the_vector_index(public_document) -> None:
    async with _session(None) as session:
        await session.execute(text("SET LOCAL enable_seqscan = off"))
        plan = await session.scalars(
            text(
                "EXPLAIN SELECT id FROM chunks ORDER BY embedding <=> "
                "(SELECT array_fill(0.1::real, ARRAY[1024])::vector) LIMIT 5"
            )
        )

    assert "ix_chunks_embedding" in "\n".join(plan.all())


async def _index(document_id: uuid.UUID) -> None:
    async with _session(None) as session:
        await index_document(session, HashingEmbedder(), document_id, options=IndexOptions())


async def test_keyword_search_ranks_the_rare_word_first(public_document) -> None:
    await _index(public_document)

    async with _session(None) as session:
        hits = await keyword_search(session, "section appeal")
        numbered = await keyword_search(session, "section 140")

    assert hits[0].hierarchy["section"] == "127"
    assert hits[0].score > hits[-1].score > 0
    assert numbered[0].hierarchy["section"] == "140"


@pytest.mark.parametrize("question", ["'; DROP TABLE chunks; --", "a & | ! ( <-> 'x", "the of", ""])
async def test_keyword_search_treats_any_input_as_plain_text(public_document, question) -> None:
    await _index(public_document)

    async with _session(None) as session:
        assert await keyword_search(session, question) == []


async def test_keyword_and_hybrid_search_never_show_another_tenants_chunks(
    public_document, make_account: Callable[..., object]
) -> None:
    await _index(public_document)
    owner, other = make_account("Owner Co"), make_account("Other Co")
    embedder = HashingEmbedder()
    question = "synthetic private appeal section 1"
    vector = embedder.embed([question])[0]
    async with _session(owner.tenant_id) as session:
        document_id = await _add_document(session, owner.tenant_id)
        values = _chunk_values(document_id, owner.tenant_id) | {
            "hierarchy": {"section": "1"},
            "embedding": embedder.embed(["synthetic private text"])[0],
            "embedding_model": embedder.model_id,
        }
        await session.execute(insert(Chunk).values(values))
        await session.commit()
        own = await keyword_search(session, "synthetic private")
        named = await section_search(session, question, vector, model_id=embedder.model_id)

    async with _session(other.tenant_id) as session:
        keyword = await keyword_search(session, question)
        hybrid = await hybrid_search(session, question, vector, model_id=embedder.model_id)

    assert document_id in {h.document_id for h in own}
    assert [h.document_id for h in named] == [document_id]
    assert {h.document_id for h in [*keyword, *hybrid]} == {public_document}


async def test_keyword_search_can_be_limited_to_documents(public_document) -> None:
    await _index(public_document)

    async with _session(None) as session:
        inside = await keyword_search(
            session, "appeal", scope=SearchScope(document_ids=[public_document])
        )
        outside = await keyword_search(
            session, "appeal", scope=SearchScope(document_ids=[uuid.uuid4()])
        )

    assert (len(inside), outside) == (1, [])


async def test_naming_a_section_finds_that_section(public_document) -> None:
    await _index(public_document)
    embedder = HashingEmbedder()
    question = "explain section 140"
    vector = embedder.embed([question])[0]

    async with _session(None) as session:
        named = await section_search(session, question, vector, model_id=embedder.model_id)
        unnamed = await section_search(session, "penalties", vector, model_id=embedder.model_id)
        hybrid = await hybrid_search(session, question, vector, model_id=embedder.model_id)

    assert [h.hierarchy["section"] for h in named] == ["140"]
    assert unnamed == []
    assert hybrid[0].hierarchy["section"] == "140"
