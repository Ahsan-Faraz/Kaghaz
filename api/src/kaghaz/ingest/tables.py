"""Ruled tables: read the cells from the PDF, then write each row as text with its headings.

A PDF stores a table as loose lines. Read left to right, a rate loses the year or person it
belongs to ("Tax Year 2026 Tax Year 2027 ... 44% 43% 42%"). Here every value is written next to
its headings instead: "Type of Company: Banking Company; Tax Year 2026: 43%."
"""

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import pairwise

import pymupdf

from kaghaz.ingest.clean import Row, strip_markers
from kaghaz.ingest.types import PageTable, TableRow

_EDGE_PT = 2.0  # cell edges closer than this are the same ruling line
_MIN_COLUMNS = 2
_MAX_HEADER_ROWS = 4
_MIN_WORDS_KEPT = 0.95
_STRAY_DOT = re.compile(r"(?<!\S)[.·](?!\S)")
_COLUMN_NUMBER = re.compile(r"^\W*\(?(?:\d{1,2}|[a-z])\)\W*$")
_SERIAL = re.compile(r"^\W*(?:s(?:r|l|erial)?\W*(?:no|number|#)?\W*|no\W*|#)$", re.IGNORECASE)
_VALUE = re.compile(r"\d\s*%|^\W*(?:rs\.?\s*)?\d[\d,.]*\W*$|\bper\s?cent\b", re.IGNORECASE)
_WORD = re.compile(r"\w+")
_NUMBERED = re.compile(r"^\W*(\d{1,3})[A-Z]{0,2}\W*$")
_ENDED = re.compile(r"[.;:]$")


def extract_tables(page: pymupdf.Page) -> list[PageTable]:
    """Tables drawn with ruling lines, in reading order. Scanned pages have none."""
    # use_layout runs a neural model per page (seconds); the ruling lines alone are enough.
    # lines_strict: the coloured boxes behind highlighted words are not cells.
    finder = page.find_tables(use_layout=False, strategy="lines_strict")  # type: ignore[no-untyped-call]  # reason: pymupdf
    found = finder.tables
    tables = [_to_table(table) for table in found]
    return sorted((t for t in tables if t is not None), key=lambda t: t["bbox"][1])


def _to_table(table: pymupdf.table.Table) -> PageTable | None:
    boxes: list[tuple[float, float, float, float]] = []
    texts: list[str] = []
    for row, contents in zip(table.rows, table.extract(), strict=True):
        for box, text in zip(row.cells, contents, strict=True):
            if box is not None:
                boxes.append((box[0], box[1], box[2], box[3]))
                texts.append(clean_cell(text or ""))
    columns = _bands([b[0] for b in boxes], [b[2] for b in boxes])
    bands = _bands([b[1] for b in boxes], [b[3] for b in boxes])
    if len(columns) < _MIN_COLUMNS or not bands:
        return None
    rows = [
        TableRow(
            top=round(top, 2),
            bottom=round(bottom, 2),
            cells=[_cell_at((x0 + x1) / 2, (top + bottom) / 2, boxes) for x0, x1 in columns],
        )
        for top, bottom in bands
    ]
    return PageTable(bbox=[round(float(v), 2) for v in table.bbox], texts=texts, rows=rows)


def _bands(starts: Sequence[float], ends: Sequence[float]) -> list[tuple[float, float]]:
    """Intervals between neighbouring cell edges."""
    edges: list[float] = []
    for edge in sorted((*starts, *ends)):
        if not edges or edge - edges[-1] > _EDGE_PT:
            edges.append(edge)
    return list(pairwise(edges))


def _cell_at(x: float, y: float, boxes: Sequence[tuple[float, float, float, float]]) -> int:
    for index, (x0, y0, x1, y1) in enumerate(boxes):
        if x0 <= x <= x1 and y0 <= y <= y1:
            return index
    return -1


def clean_cell(text: str) -> str:
    """Cell text on one line, without amendment markers and watermark specks."""
    return strip_markers(_STRAY_DOT.sub(" ", " ".join(text.split())))


@dataclass(frozen=True, slots=True)
class _Head:
    """Headings of a table that ends a page: it may continue on the next one without them."""

    columns: tuple[str, ...]
    page_no: int
    last_serial: int | None


def write_tables(rows: Sequence[Row], tables: Mapping[int, Sequence[PageTable]]) -> list[Row]:
    """Replace the lines of each table by one line per table row, headings included.

    Args:
        rows: Cleaned body rows of a document (see :func:`kaghaz.ingest.clean.body_rows`).
        tables: Tables by 1-based page number.

    Returns:
        The rows in order. Table rows whose lines were cleaned away (repealed tables in
        footnotes) stay away, and a table that would lose words is left as it was.
    """
    by_page: dict[int, list[Row]] = {}
    for row in rows:
        by_page.setdefault(row.page_no, []).append(row)
    out: list[Row] = []
    head: _Head | None = None
    for page_no, page_rows in by_page.items():
        body = page_rows
        for table in tables.get(page_no, ()):
            body, head = _write_table(body, table, head, page_no)
        out.extend(body)
    return out


def _write_table(
    body: list[Row], table: PageTable, head: _Head | None, page_no: int
) -> tuple[list[Row], _Head | None]:
    inside = [n for n, row in enumerate(body) if _in_table(row, table["bbox"])]
    if not inside or inside != list(range(inside[0], inside[-1] + 1)):
        return body, head
    lines = [body[n] for n in inside]
    grid = [[table["texts"][c] if c >= 0 else "" for c in row["cells"]] for row in table["rows"]]
    if not _keeps_words(lines, table["texts"]):
        return body, head
    size, columns = _headings(grid, table["rows"])
    if columns is None:
        at_top = not any(_WORD.search(strip_markers(row.text)) for row in body[: inside[0]])
        continued = head is not None and at_top and _continues(head, page_no, grid)
        columns = head.columns if head is not None and continued else ("",) * len(grid[0])
    at_end = not any(_WORD.search(strip_markers(row.text)) for row in body[inside[-1] + 1 :])
    head = _Head(columns, page_no, _serial(grid[-1])) if at_end else None
    written = _written_rows(lines, table, grid, size, columns)
    if not written:  # headings only; the rows follow on the next page
        return body, head
    return [*body[: inside[0]], *written, *body[inside[-1] + 1 :]], head


def _continues(head: _Head, page_no: int, grid: Sequence[Sequence[str]]) -> bool:
    """Whether a table without headings goes on from the end of the page before.

    Borrowed headings that belong to another table would give a rate the wrong meaning, so
    row numbers must go on too wherever both parts have them.
    """
    if head.page_no != page_no - 1 or len(head.columns) != len(grid[0]):
        return False
    first = next((n for row in grid if (n := _serial(row)) is not None), None)
    if head.last_serial is None or first is None:
        return True
    return head.last_serial <= first <= head.last_serial + 1


def _serial(row: Sequence[str]) -> int | None:
    match = _NUMBERED.match(row[0])
    return int(match[1]) if match else None


def _in_table(row: Row, bbox: Sequence[float]) -> bool:
    middle = (row.bbox[1] + row.bbox[3]) / 2
    centre = (row.bbox[0] + row.bbox[2]) / 2
    return bbox[1] <= middle <= bbox[3] and bbox[0] <= centre <= bbox[2]


def _keeps_words(lines: Sequence[Row], texts: Sequence[str]) -> bool:
    """Whether the cells hold (nearly) every word of the lines they would replace."""
    wanted = Counter(_WORD.findall(strip_markers(" ".join(line.text for line in lines))))
    missing = wanted - Counter(_WORD.findall(" ".join(texts)))
    return missing.total() <= (1 - _MIN_WORDS_KEPT) * wanted.total()


def _headings(
    grid: Sequence[Sequence[str]], rows: Sequence[TableRow]
) -> tuple[int, tuple[str, ...] | None]:
    """How many rows are headings (column numbers included), and the heading of each column."""
    numbers = next(
        (n for n, row in enumerate(grid[: _MAX_HEADER_ROWS + 1]) if _is_number_row(row)), None
    )
    if numbers is not None:
        size, titles = numbers + 1, numbers
    else:
        size = 0
        while size < min(_MAX_HEADER_ROWS, len(grid) - 1) and _is_heading(grid, rows, size):
            size += 1
        titles = size
    if titles == 0:
        return size, None
    columns = []
    for column in range(len(grid[0])):
        parts = [grid[n][column] for n in range(titles)]
        columns.append(", ".join(dict.fromkeys(p for p in parts if p)))
    return size, tuple(columns)


def _is_number_row(row: Sequence[str]) -> bool:
    """A row like ``(1) (2) (3)``."""
    filled = [text for text in row if text]
    return len(filled) >= _MIN_COLUMNS and all(_COLUMN_NUMBER.match(text) for text in filled)


def _is_heading(grid: Sequence[Sequence[str]], rows: Sequence[TableRow], index: int) -> bool:
    """The first row if it holds no values, and rows below that complete a merged heading."""
    if any(_VALUE.search(text) or text[:1].isdigit() for text in grid[index]):
        return False
    if index == 0:
        return len({c for c in rows[0]["cells"] if c >= 0}) >= _MIN_COLUMNS
    return bool(set(rows[index]["cells"]) & set(rows[index - 1]["cells"]) - {-1})


def _written_rows(
    lines: Sequence[Row],
    table: PageTable,
    grid: Sequence[Sequence[str]],
    size: int,
    columns: Sequence[str],
) -> list[Row]:
    """The body rows as text; only rows that still have a line on the page."""
    out: list[Row] = []
    index = size
    while index < len(grid):
        row, cells = table["rows"][index], table["rows"][index]["cells"]
        heads = columns
        if _heads_next(table["rows"], grid, index):
            # "Banking Company | Tax Year 2025 | Tax Year 2026" above "| 44% | 43%"
            heads = [columns[0], *grid[index][1:]]
            index += 1
            cells = table["rows"][index]["cells"]
        bottom = table["rows"][index]["bottom"]
        own = [ln for ln in lines if row["top"] <= (ln.bbox[1] + ln.bbox[3]) / 2 <= bottom]
        index += 1
        if not own:
            continue
        distinct = [c for c in dict.fromkeys(cells) if c >= 0 and table["texts"][c]]
        if len(distinct) < _MIN_COLUMNS:  # a full-width line: often a real heading
            out.extend(line for line in own if line not in out)
            continue
        out.append(
            replace(
                own[0],
                text=_sentence(distinct, cells, table["texts"], heads),
                bbox=(table["bbox"][0], row["top"], table["bbox"][2], bottom),
                is_bold=False,
            )
        )
    return out


def _heads_next(rows: Sequence[TableRow], grid: Sequence[Sequence[str]], index: int) -> bool:
    """Whether this row only names the columns of the row below, under one merged first cell."""
    if index + 1 >= len(rows) or rows[index]["cells"][0] != rows[index + 1]["cells"][0]:
        return False
    here, below = grid[index][1:], grid[index + 1][1:]
    named = all(here) and not any(_VALUE.search(text) for text in here)
    return named and all(_VALUE.search(text) for text in below)


def _sentence(
    distinct: Sequence[int], cells: Sequence[int], texts: Sequence[str], heads: Sequence[str]
) -> str:
    parts = []
    for cell in distinct:
        head = next((h for h, c in zip(heads, cells, strict=True) if c == cell and h), "")
        numbering = _SERIAL.match(head) or (not head and _NUMBERED.match(texts[cell]))
        if numbering and cell == cells[0]:  # the law cites rows: "mentioned in S. No. 1 and 2"
            parts.append(f"S. No. {texts[cell].strip(' .')}")
            continue
        parts.append(f"{head}: {texts[cell]}" if head else texts[cell])
    text = "; ".join(parts)
    return text if _ENDED.search(text) else f"{text}."
