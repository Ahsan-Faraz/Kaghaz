import pytest
from hypothesis import given
from hypothesis import strategies as st

from kaghaz.ingest.chunk import ChunkOptions, DocumentInfo, chunk_document
from tests.unit.ingest.statute import rows

pytestmark = pytest.mark.unit
LAW = DocumentInfo("Synthetic Tax Ordinance, 2001 (amended up to 30.06.2026)", "law")


def _words(text: str) -> int:
    return len(text.split())


def _chunk(*texts: str, document: DocumentInfo = LAW, **options):
    return chunk_document(
        rows(*texts), document, count_tokens=_words, options=ChunkOptions(**options)
    )


def test_breadcrumb_names_the_place_without_the_version_note() -> None:
    chunks = _chunk(
        "*CHAPTER X", "*114. Return of income.— (1) Every person shall furnish a yearly return."
    )

    assert chunks[0].text.startswith(
        "Synthetic Tax Ordinance, 2001 > Chapter X > Section 114(1): Return of income\n"
    )


def test_rules_and_schedules_use_their_own_words() -> None:
    rule = _chunk(
        "*36. Wealth statement.— Every person shall file a wealth statement yearly.",
        document=DocumentInfo("Synthetic Tax Rules, 2002", "law"),
    )
    paragraph = _chunk(
        "*THE FIRST SCHEDULE", "*1. Rates of tax.— The rate shall be as given in this table."
    )

    assert "> Rule 36: Wealth statement" in rule[0].text
    assert "> First Schedule > Paragraph 1: Rates of tax" in paragraph[0].text


def test_small_siblings_merge_but_sections_never_mix() -> None:
    chunks = _chunk(
        "*5. Penalty.— (1) A person who fails to file shall pay a penalty.",
        "(2) The penalty shall be paid within thirty days of the order.",
        "*6. Appeal.— (1) A person may appeal against an order of penalty.",
    )

    assert [c.hierarchy["section"] for c in chunks] == ["5", "6"]
    assert "within thirty days" in chunks[0].text


def test_long_subsection_splits_at_sentences_with_overlap() -> None:
    sentences = [f"Sentence {i} states one complete rule about filing returns." for i in range(40)]
    chunks = _chunk("*9. Long.— Rules follow here.", *sentences, target_tokens=60, max_tokens=80)
    bodies = [c.text.split("\n", 1)[1] for c in chunks]

    assert len(chunks) > 3
    assert all(body.endswith(".") for body in bodies)
    assert all(_words(body) <= 80 for body in bodies)
    assert bodies[2].split(".")[0] in bodies[1]


def test_omitted_sections_produce_no_chunk() -> None:
    assert _chunk("*16. ***", "*17. Omitted") == []


def test_every_line_box_is_kept_for_highlighting() -> None:
    source = rows(
        "*5. Penalty.— (1) A person who fails to file shall pay a penalty.",
        "(2) The penalty shall be paid within thirty days.",
    )

    chunk = chunk_document(source, LAW, count_tokens=_words)[0]

    assert [box["bbox"] for box in chunk.boxes] == [r.bbox for r in source]


@given(st.lists(st.integers(min_value=3, max_value=40), min_size=1, max_size=40))
def test_no_row_is_lost_when_splitting(lengths: list[int]) -> None:
    texts = [f"row{i} " + "word " * n for i, n in enumerate(lengths)]
    chunks = _chunk(*texts, target_tokens=50, max_tokens=60, min_words=0)
    joined = " ".join(c.text for c in chunks).split()

    assert all(f"row{i}" in joined for i in range(len(texts)))
