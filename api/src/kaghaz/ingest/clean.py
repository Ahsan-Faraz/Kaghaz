"""Turn raw page lines into clean body rows for chunking (pure functions, no I/O).

Removes what must not be searched or quoted as law: footnotes (amendment history and *repealed*
wording), running heads, contents pages, watermarks and illegible OCR. The raw lines stay in
``page_lines``, so nothing is lost for highlighting or for version tracking.
"""

import re
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from itertools import groupby

from kaghaz.ingest.types import BBox

_SAME_ROW_PT = 3.0
_WATERMARK_SIZE = 20.0
_WATERMARK_MAX_CHARS = 3
_EDGE_SHARE = 0.15  # running heads and page numbers live in the outer 15% of the page
_HEAD_WINDOW = 4  # three sightings within this many pages (odd/even heads alternate)
_TOC_MIN_ROWS = 8
_TOC_SHARE = 0.5
_FOOTNOTE_GAP_PT = 0.9
_SIZE_TOLERANCE = 0.4
_NOTE_SHARE = 0.6
_FRONT_MATTER_MIN_PAGES = 5
_FRONT_MATTER_SHARE = 0.1  # contents pages are only looked for in the first 10% of pages

_FOOTNOTE = re.compile(
    r"^\[?\d{1,4}[a-z]?\s*[.\]]?\s*(?:(?:The|This)\s|Sub|Clause|Section|Inserted|Substituted|Omitted|Added|"
    r"Word|Figure|Proviso|Explanation|Full|Comma|Semi|Expression|Serial|Entry|Amend)",
    re.IGNORECASE,
)
# For example: 1 Table substituted by the Finance Act, 2024. The substituted Table read as...
# Decisive at any font size: recent repeals are printed larger than the body text.
_AMENDMENT_NOTE = re.compile(
    r"^\[?\d{1,4}[a-z]?\s*[.\]]?\s*\S.{0,140}?"
    r"\b(?:substituted|omitted|inserted|added|deleted|re-?numbered)\b.{0,40}?"
    r"\b(?:by|through|though|vide|via)\b.{0,60}?\b(?:Act|Ordinance|S\.?R\.?O)\b"
    r"|^\d{1,4}\s*Sections?\s\w+\sshall\sbe\s(?:omitted|deemed)\b.{0,40}\bdeemed\b",
    re.IGNORECASE,
)
_QUOTE_TAIL_ROWS = 3
_READ_AS = re.compile(r"\bread\s+as\s+(?:follows|under)", re.IGNORECASE)
# Repealed wording is quoted, and its last line is sometimes set in another size.
_QUOTE_END = re.compile('[\u201d"][.;,\\s]*$')
_TOC_ROW = re.compile(r"^.*[A-Za-z].*?[\s.…]\s*\d{1,4}$")
_MARKER = re.compile(
    r"(?<![A-Za-z(/.\d])(?:\d{1,4}[a-z]{0,2}(?:,\s?\d{1,4}[a-z]{0,2})*|\d{1,3}[a-z]{0,2}\s)\["
)
_SPACES = re.compile(r"\s+")


@dataclass(frozen=True, slots=True)
class SourceLine:
    """A stored page line plus the page height it sits on."""

    page_no: int
    text: str
    bbox: BBox
    font_size: float | None
    is_bold: bool
    confidence: float | None
    page_height: float


@dataclass(frozen=True, slots=True)
class Row:
    """One visual row of body text (fragments on the same baseline joined)."""

    page_no: int
    text: str
    bbox: BBox
    font_size: float | None
    is_bold: bool
    page_height: float


def printed_rows(lines: Iterable[SourceLine], *, min_confidence: float) -> list[Row]:
    """Rows of a document that is not a statute: only page furniture and illegible text go.

    The footnote rules of :func:`body_rows` would cut a judgment short, because a paragraph such
    as "2. Section 7E was inserted by the Finance Act" looks like an amendment note.
    """
    return [row for rows in _without_furniture(lines, min_confidence) for row in rows]


def body_rows(lines: Iterable[SourceLine], *, min_confidence: float) -> list[Row]:
    """Clean body rows of a document, in reading order."""
    cleaned = _without_furniture(lines, min_confidence)
    front = max(_FRONT_MATTER_MIN_PAGES, int(len(cleaned) * _FRONT_MATTER_SHARE))
    texts = [
        [] if index < front and _is_contents_page(rows) else rows
        for index, rows in enumerate(cleaned)
    ]
    return [row for rows in _drop_footnotes(texts) for row in rows]


def _without_furniture(lines: Iterable[SourceLine], min_confidence: float) -> list[list[Row]]:
    pages = [
        _merge_rows([ln for ln in group if _is_legible(ln, min_confidence)])
        for _, group in groupby(lines, key=lambda ln: ln.page_no)
    ]
    heads = _running_heads(pages)
    return [
        [r for r in rows if not (_at_edge(r) and _is_page_furniture(r.text, heads))]
        for rows in pages
    ]


def strip_markers(text: str) -> str:
    """Remove amendment markers: ``exceeds 3[five] million]`` -> ``exceeds five million``."""
    unmarked = _MARKER.sub("", text)
    out: list[str] = []
    depth = 0
    for char in unmarked:
        if char == "[":
            depth += 1
        elif char == "]":
            if depth == 0:
                continue
            depth -= 1
        out.append(char)
    return _SPACES.sub(" ", "".join(out)).strip()


def _is_legible(line: SourceLine, min_confidence: float) -> bool:
    if (
        line.font_size is not None
        and line.font_size >= _WATERMARK_SIZE
        and len(line.text) <= _WATERMARK_MAX_CHARS
    ):
        return False
    return line.confidence is None or line.confidence >= min_confidence


def _merge_rows(lines: Sequence[SourceLine]) -> list[Row]:
    """Join fragments on one baseline (numbering, justified words and table cells)."""
    groups: list[list[SourceLine]] = []
    for line in sorted(lines, key=lambda ln: (ln.bbox[1], ln.bbox[0])):
        if groups and abs(line.bbox[1] - groups[-1][0].bbox[1]) <= _SAME_ROW_PT:
            groups[-1].append(line)
        else:
            groups.append([line])
    return [_join(sorted(group, key=lambda ln: ln.bbox[0])) for group in groups]


def _join(group: Sequence[SourceLine]) -> Row:
    longest = max(group, key=lambda ln: len(ln.text))
    boxes = [ln.bbox for ln in group]
    return Row(
        page_no=longest.page_no,
        text=_SPACES.sub(" ", " ".join(ln.text for ln in group)).strip(),
        bbox=(
            min(b[0] for b in boxes),
            min(b[1] for b in boxes),
            max(b[2] for b in boxes),
            max(b[3] for b in boxes),
        ),
        font_size=longest.font_size,
        is_bold=any(ln.is_bold for ln in group),
        page_height=longest.page_height,
    )


def _at_edge(row: Row) -> bool:
    top = row.page_height * _EDGE_SHARE
    return row.bbox[1] < top or row.bbox[3] > row.page_height - top


def _head_key(text: str) -> str:
    return re.sub(r"[\d_\W]+", " ", text).strip().lower()


def _is_page_furniture(text: str, heads: set[str]) -> bool:
    return text.strip(" -.").isdigit() or _head_key(text) in heads


def _running_heads(pages: Sequence[Sequence[Row]]) -> set[str]:
    """Edge texts repeated on at least three nearby pages.

    Nearby matters: "PART I" tops many pages of a statute as a real heading, far apart.
    """
    seen: dict[str, list[int]] = {}
    for index, rows in enumerate(pages):
        for key in {_head_key(r.text) for r in rows if _at_edge(r)} - {""}:
            seen.setdefault(key, []).append(index)
    return {
        key
        for key, at in seen.items()
        if any(third - first <= _HEAD_WINDOW for first, third in zip(at, at[2:], strict=False))
    }


def _font_sizes(pages: Sequence[Sequence[Row]]) -> tuple[float | None, float | None]:
    """The document's body size and footnote size.

    Tables are often set smaller than the body too, so the footnote size is the most common
    size of *note-like* rows below body size, not simply "smaller than body".
    """
    body: Counter[float] = Counter()
    notes: Counter[float] = Counter()
    for row in (r for rows in pages for r in rows):
        if row.font_size is not None:
            size = round(row.font_size, 1)
            body[size] += len(row.text)
            notes[size] += bool(_FOOTNOTE.match(row.text))
    if not body:
        return None, None
    body_size = body.most_common(1)[0][0]
    small = [(n, size) for size, n in notes.items() if n and size <= body_size - _FOOTNOTE_GAP_PT]
    return body_size, max(small)[1] if small else None


def _is_contents_page(rows: Sequence[Row]) -> bool:
    if len(rows) < _TOC_MIN_ROWS:
        return False
    return sum(bool(_TOC_ROW.match(r.text)) for r in rows) / len(rows) >= _TOC_SHARE


def _note_block_start(rows: Sequence[Row], note_sizes: set[float], body_size: float | None) -> int:
    """Index where the footnote block at the foot of the page begins (``len(rows)`` if none).

    The block starts at the first amendment note, or at the first note-sized row that reads
    like a note provided most of what follows is note-sized too. Note-sized rows directly
    above it are notes continued from the page before.
    """

    def small(row: Row) -> bool:
        size = row.font_size
        if size is None or (body_size is not None and abs(size - body_size) <= _SIZE_TOLERANCE):
            return False
        return any(abs(size - note) <= _SIZE_TOLERANCE for note in note_sizes)

    def is_note(row: Row) -> bool:
        return bool(_FOOTNOTE.match(row.text) or _AMENDMENT_NOTE.match(row.text))

    start = next((i for i, r in enumerate(rows) if small(r) and is_note(r)), len(rows))
    if sum(map(small, rows[start:])) < _NOTE_SHARE * len(rows[start:]):
        start = len(rows)
    amended = next((i for i, r in enumerate(rows) if _AMENDMENT_NOTE.match(r.text)), len(rows))
    start = min(start, amended)
    while start > 0:
        if small(rows[start - 1]) or is_note(rows[start - 1]):
            start -= 1
        elif above := _old_wording_tail(rows, start, small, body_size):
            start = above
        else:
            break
    return start


def _old_wording_tail(
    rows: Sequence[Row], end: int, small: Callable[[Row], bool], body_size: float | None
) -> int:
    """Index of the first odd-sized row that ends a small-print quotation (0 if none).

    ``rows[end - 1]`` must close a quote, or be plain text larger than the body, with small
    print at most a few rows above. (Smaller odd sizes are used by tariff tables.)
    """
    last = rows[end - 1]
    larger = (
        not last.is_bold
        and last.font_size is not None
        and body_size is not None
        and last.font_size > body_size + _SIZE_TOLERANCE
    )
    if not (larger or _QUOTE_END.search(last.text)):
        return 0
    for first in range(end - 1, max(end - 1 - _QUOTE_TAIL_ROWS, 0), -1):
        if small(rows[first - 1]):
            return first
    return 0


def _old_wording_continues(block: Sequence[Row]) -> bool:
    """Whether quoted old wording runs on to the next page."""
    text = " ".join(r.text for r in block)
    opened = max([text.rfind("\u201c"), *(m.start() for m in _READ_AS.finditer(text))])
    return opened > text.rfind("\u201d")


def _drop_footnotes(pages: Sequence[Sequence[Row]]) -> list[Sequence[Row]]:
    """Cut each page's footnote block, including notes continued from the page before.

    A small-print run with no note marker is kept unless the previous page ended in notes:
    it is then more likely a table than a footnote.
    """
    body_size, note_size = _font_sizes(pages)
    usual = {note_size} if note_size is not None else set()
    out: list[Sequence[Row]] = []
    # Larger-than-body sizes of the previous page's notes, which may continue on this page.
    # Smaller ones are likely tables, unless old wording is still open and the page starts in it.
    carried: set[float] = set()
    continued: float | None = None
    in_notes = False
    for rows in pages:
        if continued is not None and rows and rows[0].font_size == continued:
            carried.add(continued)
        cut = _note_block_start(rows, usual | carried, body_size)
        block = rows[cut:]
        noted = any(_FOOTNOTE.match(r.text) or _AMENDMENT_NOTE.match(r.text) for r in block)
        in_notes = bool(block) and (noted or in_notes)
        out.append(rows[:cut] if in_notes else rows)
        sizes = {r.font_size for r in block if r.font_size is not None} if in_notes else set()
        carried = {s for s in sizes if body_size is not None and s > body_size + _SIZE_TOLERANCE}
        open_quote = in_notes and _old_wording_continues(block)
        continued = block[-1].font_size if open_quote else None
    return out
