"""Judgments are split along their own paragraph numbers."""

import pytest

from kaghaz.ingest.case_passages import on_pages, split_judgment
from kaghaz.ingest.chunk import ChunkOptions
from kaghaz.ingest.clean import Row, SourceLine, printed_rows

pytestmark = pytest.mark.unit
SMALL = ChunkOptions(target_tokens=12, max_tokens=40, min_words=3)
WORDS = "the court has heard both sides about this tax"


def _row(text: str, page: int = 1, y: float = 100) -> Row:
    return Row(page, text, (72, y, 500, y + 12), 11, is_bold=False, page_height=842)


def _split(rows: list[Row]):
    return split_judgment(rows, "A v. B", count_tokens=lambda t: len(t.split()), options=SMALL)


def test_a_passage_has_the_case_name_its_paragraph_and_its_place() -> None:
    passages = _split(
        [
            _row(f"Heading and {WORDS}"),
            _row(f"2. First, {WORDS}", 1, 300),
            _row(f"3. Then {WORDS}", 2),
        ]
    )

    assert [p.paragraph for p in passages] == [None, "2", "3"]
    assert passages[1].text == f"A v. B\n2. First, {WORDS}"
    assert passages[2].page_start == 2
    assert passages[2].boxes[0]["bbox"] == (72, 100, 500, 112)


def test_a_list_of_parties_is_not_the_numbering() -> None:
    rows = [_row(f"{n}. Party with {WORDS}") for n in (1, 2)]
    rows += [_row(f"{n}. Paragraph says {WORDS}") for n in (2, 3, 4, 6)]

    assert [p.paragraph for p in _split(rows)][-4:] == ["2", "3", "4", "6"]


def test_a_long_list_of_petitions_is_not_the_numbering() -> None:
    rows = [_row(f"{n}. Petition by {WORDS}") for n in range(1, 60)]
    rows += [_row(f"{n}. Paragraph says {WORDS * 8}") for n in (1, 2, 3)]

    assert [p.paragraph for p in _split(rows) if "Paragraph" in p.text] == ["1", "2", "3"]


def test_a_judgment_without_numbers_still_has_passages() -> None:
    assert [p.paragraph for p in _split([_row(f"Order: {WORDS}")])] == [None]


def test_only_the_judgments_own_pages_are_used() -> None:
    rows = [_row("letter", 1), _row("judgment", 2), _row("annex", 3)]

    assert [r.text for r in on_pages(rows, [2])] == ["judgment"]
    assert on_pages(rows, None) == rows


def test_a_paragraph_about_an_amendment_does_not_end_the_page() -> None:
    texts = ["2. Section 7E was inserted by the Finance Act, 2022.", "It taxes deemed income."]
    lines = [
        SourceLine(1, t, (72, 300 + 20 * n, 500, 312 + 20 * n), 11, False, None, 842)
        for n, t in enumerate(texts)
    ]

    assert [r.text for r in printed_rows(lines, min_confidence=0.6)] == texts
