"""Ruled tables: cells from a synthetic PDF, and rows written with their headings."""

import pymupdf
import pytest

from kaghaz.ingest.chunk import ChunkOptions, DocumentInfo, chunk_document
from kaghaz.ingest.clean import Row
from kaghaz.ingest.tables import extract_tables, write_tables
from kaghaz.ingest.types import PageTable
from tests.unit.ingest.statute import rows

pytestmark = pytest.mark.unit
Cell = tuple[int, int, int, int, str]  # first column, first row, last column, last row, text


def _pdf_page(cells: list[Cell]) -> pymupdf.Page:
    page = pymupdf.open().new_page()
    for c0, r0, c1, r1, text in cells:
        box = pymupdf.Rect(60 + c0 * 110, 100 + r0 * 30, 170 + c1 * 110, 130 + r1 * 30)
        page.draw_rect(box, color=(0, 0, 0), width=0.7)
        inner = pymupdf.Rect(box.x0 + 4, box.y0 + 6, box.x1, box.y1)
        page.insert_textbox(inner, text, fontsize=8)
    return page


def _table(grid: list[list[str]], *, top: float = 100) -> PageTable:
    """A table without merged cells, 12 pt per row like ``statute.rows``."""
    width = len(grid[0])
    return PageTable(
        bbox=[70, top, 402, top + 12 * len(grid)],
        texts=[text for row in grid for text in row],
        rows=[
            {
                "top": top + 12 * n,
                "bottom": top + 12 * (n + 1),
                "cells": list(range(n * width, (n + 1) * width)),
            }
            for n in range(len(grid))
        ],
    )


def _lines(grid: list[list[str]], *, page: int = 1, start: int = 0) -> list[Row]:
    return [
        Row(page, " ".join(r), (72, 101 + n * 12, 400, 111 + n * 12), 10, False, 842.0)
        for n, r in enumerate(grid, start=start)
    ]


HEAD = [["S. No.", "Income", "Rate of Tax"], ["(1)", "(2)", "(3)"]]
LOW, HIGH = ["1.", "Up to Rs. 100", "2%"], ["2.", "Above Rs. 100", "3%"]


def test_value_keeps_the_year_named_above_it_under_a_merged_cell() -> None:
    page = _pdf_page(
        [
            (0, 0, 0, 0, "Type of Company"),
            (1, 0, 2, 0, "Rate of Tax"),
            (0, 1, 0, 2, "Banking Company"),
            (1, 1, 1, 1, "Tax Year 2026"),
            (2, 1, 2, 1, "Tax Year 2027"),
            (1, 2, 1, 2, "43%"),
            (2, 2, 2, 2, "42%"),
            (0, 3, 0, 3, "Small Company"),
            (1, 3, 2, 3, "20%"),
        ]
    )
    tables = extract_tables(page)
    lines = [
        Row(1, text, (62, y, 380, y + 8), 8, False, 842.0)
        for y, text in (
            (108, "Type of Company Rate of Tax"),
            (138, "Banking Company Tax Year 2026 Tax Year 2027"),
            (168, "43% 42%"),
            (198, "Small Company 20%"),
        )
    ]

    written = [row.text for row in write_tables(lines, {1: tables})]

    assert written == [
        "Type of Company: Banking Company; Tax Year 2026: 43%; Tax Year 2027: 42%.",
        "Type of Company: Small Company; Rate of Tax: 20%.",
    ]


def test_highlighted_words_are_not_a_table() -> None:
    page = pymupdf.open().new_page()
    for n, text in enumerate(("7. Determination of", "tax", "liability", "for a person")):
        box = pymupdf.Rect(
            60 + n % 2 * 110, 100 + n // 2 * 14, 170 + n % 2 * 110, 114 + n // 2 * 14
        )
        page.draw_rect(box, color=None, fill=(1, 1, 0))
        page.insert_text((box.x0 + 2, box.y1 - 3), text, fontsize=8)

    assert extract_tables(page) == []


def test_page_without_ruled_tables_has_none(digital_pdf: bytes) -> None:
    with pymupdf.open(stream=digital_pdf, filetype="pdf") as pdf:
        assert extract_tables(pdf[0]) == []


def test_text_around_a_table_stays_in_place() -> None:
    grid = [*HEAD, LOW]
    around = _lines([["The rate is:"], *grid, ["Provided that it is paid."]])

    written = write_tables(around, {1: [_table(grid, top=112)]})

    assert [r.text for r in written] == [
        "The rate is:",
        "S. No. 1; Income: Up to Rs. 100; Rate of Tax: 2%.",
        "Provided that it is paid.",
    ]


def test_table_continued_on_the_next_page_keeps_its_headings() -> None:
    first, second = [*HEAD, LOW], [HIGH]

    written = write_tables(
        [*_lines(first), *_lines(second, page=2)], {1: [_table(first)], 2: [_table(second)]}
    )

    assert written[-1].text == "S. No. 2; Income: Above Rs. 100; Rate of Tax: 3%."
    assert written[-1].page_no == 2


@pytest.mark.parametrize(
    ("after_first", "second"),
    [
        ([["Section 9. Something else follows."]], HIGH),  # the first table ended mid-page
        ([], ["7.", "Fertilizer", "5%"]),  # the numbering does not go on
    ],
)
def test_headings_are_never_borrowed_from_an_unrelated_table(after_first, second) -> None:
    first = [*HEAD, LOW]
    lines = [*_lines(first), *_lines(after_first, start=3), *_lines([second], page=2)]

    written = write_tables(lines, {1: [_table(first)], 2: [_table([second])]})

    assert "Income" not in written[-1].text
    assert "Rate of Tax" not in written[-1].text


def test_table_that_would_lose_words_is_left_as_it_was() -> None:
    grid = [*HEAD, LOW]
    lines = _lines([*HEAD, ["1.", "Up to Rs. 100 for resident widows and orphans only", "2%"]])

    assert write_tables(lines, {1: [_table(grid)]}) == lines


def test_repealed_table_removed_with_the_footnotes_stays_away() -> None:
    lines = rows("The rate is five per cent.")

    assert write_tables(lines, {1: [_table([*HEAD, LOW], top=400)]}) == lines


def test_heading_inside_a_table_frame_is_still_a_heading() -> None:
    grid = [*HEAD, LOW, ["Division II Rates of Super Tax", "", ""]]
    lines = _lines(grid)

    written = write_tables(lines, {1: [_table(grid)]})

    assert written[-1] == lines[-1]


def test_rate_passage_names_the_tax_of_its_division() -> None:
    chunks = chunk_document(
        rows(
            "*THE FIRST SCHEDULE",
            "*PART I",
            "*Division IIB",
            "*Super Tax on high earning persons",
            "Income: Above Rs. 100 million; Rate of Tax: 3% of the income of the person.",
            "*Division III",
            "The rate of tax on dividends is as follows for every person in the table.",
        ),
        DocumentInfo("Synthetic Tax Ordinance, 2001", "law"),
        count_tokens=lambda text: len(text.split()),
        options=ChunkOptions(),
    )

    assert "Division IIB: Super Tax on high earning persons\n" in chunks[0].text
    assert chunks[0].hierarchy["division_title"] == "Super Tax on high earning persons"
    assert "division_title" not in chunks[1].hierarchy
