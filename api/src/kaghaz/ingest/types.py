"""Value objects produced by the extraction stages (pure data, no I/O)."""

from dataclasses import dataclass, field
from typing import TypedDict

from kaghaz.core.enums import TextSource

BBox = tuple[float, float, float, float]
"""``(x0, y0, x1, y1)`` in PDF points, origin top-left (PDF.js-friendly)."""


@dataclass(frozen=True, slots=True)
class TextLine:
    """One visual line of text."""

    text: str
    bbox: BBox
    source: TextSource
    font_size: float | None = None
    is_bold: bool = False
    confidence: float | None = None


class LayoutBlock(TypedDict):
    """A Docling layout region (heading, paragraph, list item, table...)."""

    label: str
    bbox: list[float]
    text: str


class TableRow(TypedDict):
    """One row: its vertical extent and, per column, the index of the cell covering it."""

    top: float
    bottom: float
    cells: list[int]  # index into PageTable["texts"]; -1 where no cell was found


class PageTable(TypedDict):
    """A table on one page. A merged cell appears under every row and column it spans."""

    bbox: list[float]
    texts: list[str]
    rows: list[TableRow]


@dataclass(frozen=True, slots=True)
class ParsedPage:
    """Everything extracted from one page."""

    page_no: int  # 1-based
    width: float
    height: float
    ocr_used: bool
    lines: list[TextLine]
    layout: list[LayoutBlock] = field(default_factory=list)
    tables: list[PageTable] = field(default_factory=list)
