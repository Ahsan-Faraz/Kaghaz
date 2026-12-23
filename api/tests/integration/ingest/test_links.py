"""Fetching the rate table a section names, from a real database."""

import uuid
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import date

import pytest
from sqlalchemy import delete, select

from kaghaz.core.types import TaxYear
from kaghaz.db.models import Chunk, Document
from kaghaz.ingest.versions import apply_versions
from kaghaz.rag.links import add_rate_tables
from kaghaz.rag.retrieve import to_result
from kaghaz.rag.schemas import RetrievedChunk, SearchScope
from tests.integration.ingest.test_index import _session
from tests.integration.ingest.test_versions import LAW, _add

pytestmark = [pytest.mark.integration, pytest.mark.security]
TABLE = {"schedule": "FIRST", "part": "IV", "division": "X"}


def _edition(rate: str) -> list[tuple[dict[str, str], str]]:
    return [
        ({"section": "5"}, "levy at the rate in Division X of Part IV of the First Schedule"),
        (TABLE, f"levy rate {rate}"),
        (TABLE, "levy rate, second page"),
        (TABLE | {"division": "XI"}, "another levy"),
    ]


@pytest.fixture
async def editions(stack) -> AsyncIterator[dict[int, uuid.UUID]]:
    async with _session(None) as session:
        ids = {
            2026: await _add(session, f"{LAW} (2025)", _edition("9%"), starts=date(2025, 7, 1)),
            2027: await _add(session, f"{LAW} (2026)", _edition("4%"), starts=date(2026, 7, 1)),
        }
        await apply_versions(session)
        yield ids
        await session.execute(delete(Document).where(Document.id.in_(ids.values())))
        await session.commit()


async def _passages(document_id: uuid.UUID) -> list[RetrievedChunk]:
    async with _session(None) as session:
        rows = await session.scalars(
            select(Chunk).where(Chunk.document_id == document_id).order_by(Chunk.chunk_no)
        )
        return [to_result(chunk, LAW, 0.5) for chunk in rows]


async def test_table_of_the_same_edition_follows_its_section(editions) -> None:
    section, first, second, other = await _passages(editions[2026])

    async with _session(None) as session:
        found = await add_rate_tables(
            session, [section, other], [section], scope=SearchScope(tax_year=TaxYear(2026))
        )

    assert [c.chunk_id for c in found] == [
        section.chunk_id,
        first.chunk_id,
        second.chunk_id,
        other.chunk_id,
    ]
    assert "9%" in found[1].text


async def test_long_tables_are_cut_and_the_best_ranked_part_comes_first(editions) -> None:
    section, _, second, _ = await _passages(editions[2027])

    async with _session(None) as session:
        found = await add_rate_tables(
            session,
            [section],
            [section, second],
            scope=SearchScope(tax_year=TaxYear(2027)),
            limit=1,
        )

    assert [c.chunk_id for c in found] == [section.chunk_id, second.chunk_id]


async def test_table_outside_the_tax_year_is_never_added(editions) -> None:
    section, *_ = await _passages(editions[2027])

    async with _session(None) as session:
        found = await add_rate_tables(
            session, [section], [section], scope=SearchScope(tax_year=TaxYear(2026))
        )

    assert found == [section]


async def test_every_named_table_gets_a_part_before_any_gets_a_second(editions) -> None:
    section, first, _, other = await _passages(editions[2027])
    names_another = replace(
        section, chunk_id=uuid.uuid4(), text="see Division XI of Part IV of the First Schedule"
    )
    fillers = [replace(section, chunk_id=uuid.uuid4(), text="no table") for _ in range(5)]

    async with _session(None) as session:
        found = await add_rate_tables(
            session,
            [section, *fillers, names_another],  # far down the list, but still followed
            [],
            scope=SearchScope(tax_year=TaxYear(2027)),
            limit=2,
        )

    ids = [c.chunk_id for c in found]
    assert ids[:2] == [section.chunk_id, first.chunk_id]
    assert ids[-2:] == [names_another.chunk_id, other.chunk_id]
