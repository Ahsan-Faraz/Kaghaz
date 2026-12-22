"""Builders for synthetic statute rows (invented wording, real numbering style)."""

from kaghaz.ingest.clean import Row, SourceLine

PAGE_HEIGHT = 842.0


def line(
    text: str,
    *,
    page: int = 1,
    y: float = 300,
    x: float = 72,
    size: float | None = 10,
    bold: bool = False,
    confidence: float | None = None,
) -> SourceLine:
    return SourceLine(page, text, (x, y, x + 200, y + 10), size, bold, confidence, PAGE_HEIGHT)


def rows(*texts: str) -> list[Row]:
    """Rows down one page; a leading ``*`` marks bold."""
    return [
        Row(1, t.lstrip("*"), (72, 100 + i * 12, 400, 110 + i * 12), 10, t[0] == "*", PAGE_HEIGHT)
        for i, t in enumerate(texts)
    ]
