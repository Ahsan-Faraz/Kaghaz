"""Finding the rate table a section names."""

import uuid

import pytest

from kaghaz.rag.links import TableAddress, tables_named_in
from kaghaz.rag.schemas import RetrievedChunk

pytestmark = pytest.mark.unit
DOCUMENT = uuid.uuid4()


def _section(text: str, **hierarchy: str) -> RetrievedChunk:
    place = hierarchy or {"section": "5"}
    return RetrievedChunk(uuid.uuid4(), DOCUMENT, "Synthetic Act, 1990", place, text, 1, 1, 0.9)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("at the rate specified in Division X of Part IV of the First Schedule", [("IV", "X")]),
        ("rates in Division V Part IV of the First Schedule", [("IV", "V")]),
        ("rate in Division IC ofPart III ofthe First Schedule", [("III", "IC")]),
        ("Division I or II of Part- I of First Schedule", [("I", "I"), ("I", "II")]),
        ("Division Xl of Part 1 of the First Schedule", [("I", "XI")]),
        ("Division X of Part IV of the Second Schedule", []),
        ("Division III of this Part", []),
    ],
)
def test_table_names_are_read_from_pdf_text(text: str, expected: list[tuple[str, str]]) -> None:
    assert tables_named_in(_section(text)) == [
        TableAddress(DOCUMENT, part, division) for part, division in expected
    ]


def test_a_table_that_mentions_another_table_is_not_followed() -> None:
    text = "as specified in Division II of Part I of the First Schedule"

    assert tables_named_in(_section(text, schedule="FIRST", division="VII")) == []
