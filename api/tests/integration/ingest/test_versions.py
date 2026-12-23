"""Editions, amendment links and the tax-year filter against a real database."""

import uuid
from collections.abc import AsyncIterator, Callable
from datetime import date

import pytest
from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.types import TaxYear
from kaghaz.db.models import Chunk, Document
from kaghaz.ingest.versions import apply_versions
from kaghaz.rag.hybrid import hybrid_search
from kaghaz.rag.retrieve import keyword_search, section_search, vector_search
from kaghaz.rag.schemas import SearchScope
from kaghaz.rag.timefilter import amendment_notes
from tests.integration.ingest.test_index import HashingEmbedder, _session

pytestmark = pytest.mark.integration
LAW = "Synthetic Levy Act, 1990"
QUESTION = "levy rate section 5"


async def _add(
    session: AsyncSession,
    title: str,
    texts: list[tuple[dict[str, str], str]],
    *,
    kind: str = "law",
    starts: date | None = None,
    tenant: uuid.UUID | None = None,
) -> uuid.UUID:
    document = Document(
        tenant_id=tenant,
        kind=kind,
        title=title,
        storage_key="unused",
        sha256=uuid.uuid4().bytes * 2,
        size_bytes=1,
        status="ready",
        page_count=1,
        effective_from=starts,
    )
    session.add(document)
    await session.flush()
    embedder = HashingEmbedder()
    common = {"document_id": document.id, "tenant_id": tenant, "page_start": 1, "page_end": 1}
    await session.execute(
        insert(Chunk),
        [
            common
            | {
                "chunk_no": n,
                "bboxes": [{"page": 1, "bbox": [72, 72, 300, 84]}],
                "hierarchy": hierarchy,
                "text": f"{title}\n{text}",
                "token_count": 9,
                "embedding": embedder.embed([text])[0],
                "embedding_model": embedder.model_id,
            }
            for n, (hierarchy, text) in enumerate(texts, start=1)
        ],
    )
    await session.commit()
    return document.id


@pytest.fixture
async def editions(stack) -> AsyncIterator[dict[str, uuid.UUID]]:
    async with _session(None) as session:
        ids = {
            "old": await _add(
                session,
                f"{LAW} (up to 2025)",
                [
                    ({"section": "5"}, "levy rate nine percent"),
                    ({"section": "6"}, "levy records"),
                    ({"section": "5", "schedule": "FIRST"}, "levy forms"),
                ],
                starts=date(2025, 7, 1),
            ),
            "new": await _add(
                session,
                f"{LAW} (up to 2026)",
                [({"section": "5"}, "levy rate four percent"), ({"section": "6"}, "levy records")],
                starts=date(2026, 7, 1),
            ),
            "act": await _add(
                session,
                "Finance Act, 2026",
                [
                    (
                        {"section": "4", "section_title": f"Amendments of the {LAW} (I of 1990)"},
                        "(1) in section 5, for the word “nine”, the word “four” is substituted;",
                    )
                ],
                kind="finance_act",
                starts=date(2026, 7, 1),
            ),
            "undated": await _add(
                session, "Undated Levy Rules", [({"section": "5"}, "levy rate unknown")]
            ),
        }
        await apply_versions(session)
        yield ids
        await session.execute(delete(Document).where(Document.id.in_(ids.values())))
        await session.commit()


async def _found(session: AsyncSession, year: int) -> list[set[uuid.UUID]]:
    embedder = HashingEmbedder()
    vector, scope = embedder.embed([QUESTION])[0], SearchScope(tax_year=TaxYear(year))
    model = embedder.model_id
    results = [
        await vector_search(session, vector, model_id=model, scope=scope),
        await keyword_search(session, QUESTION, scope=scope),
        await section_search(session, QUESTION, vector, model_id=model, scope=scope),
        await hybrid_search(session, QUESTION, vector, model_id=model, scope=scope),
    ]
    return [{hit.document_id for hit in hits} for hits in results]


async def test_every_search_returns_only_the_edition_in_force(editions) -> None:
    async with _session(None) as session:
        old_year = await _found(session, 2026)
        new_year = await _found(session, 2027)
        before = await _found(session, 2025)

    assert all(editions["old"] in found for found in old_year)
    assert all(editions["new"] in found for found in new_year)
    assert not any({editions["new"], editions["undated"]} & found for found in old_year)
    assert not any({editions["old"], editions["undated"]} & found for found in new_year)
    assert old_year[2] == {editions["old"]}
    assert before == [set()] * 4  # no edition loaded: nothing, rather than the wrong law


async def test_changed_section_is_linked_to_the_act_and_unchanged_one_is_not(editions) -> None:
    embedder = HashingEmbedder()
    scope = SearchScope(tax_year=TaxYear(2026))
    async with _session(None) as session:
        hits = await vector_search(
            session, embedder.embed(["levy"])[0], model_id=embedder.model_id, scope=scope
        )
        notes = await amendment_notes(session, hits)
        repeat = await apply_versions(session)
        links = await session.scalars(
            select(Chunk.amended_by).where(Chunk.document_id == editions["old"])
        )

    changed = {h.chunk_id for h in hits if h.hierarchy == {"section": "5"}}
    assert {n.chunk_id for n in notes} == changed
    assert (notes[0].act_title, notes[0].from_tax_year) == ("Finance Act, 2026", TaxYear(2027))
    assert repeat[editions["old"]] == 1
    assert sorted(map(len, links)) == [0, 0, 1]  # repeating does not duplicate links


async def test_own_documents_stay_visible_for_any_tax_year(
    editions, make_account: Callable[..., object]
) -> None:
    account = make_account("Levy Co")
    async with _session(account.tenant_id) as session:
        own = await _add(
            session,
            "Synthetic notice",
            [({}, "levy rate notice")],
            kind="notice",
            tenant=uuid.UUID(account.tenant_id),
        )
        scope = SearchScope(tax_year=TaxYear(2026))
        found = {h.document_id for h in await keyword_search(session, "levy rate", scope=scope)}

    assert own in found
    assert editions["new"] not in found


async def test_public_only_leaves_uploads_out_of_every_search(editions, make_account) -> None:
    tenant = make_account().tenant_id
    embedder = HashingEmbedder()
    vector, model = embedder.embed([QUESTION])[0], embedder.model_id
    async with _session(tenant) as session:
        upload = await _add(
            session,
            "Synthetic notice",
            [({"section": "5"}, "levy rate section 5")],
            kind="notice",
            tenant=uuid.UUID(tenant),
        )
        for public_only in (False, True):
            scope = SearchScope(public_only=public_only)
            results = [
                await vector_search(session, vector, model_id=model, scope=scope),
                await keyword_search(session, QUESTION, scope=scope),
                await section_search(session, QUESTION, vector, model_id=model, scope=scope),
            ]
            for hits in results:
                assert (upload in {h.document_id for h in hits}) is not public_only
