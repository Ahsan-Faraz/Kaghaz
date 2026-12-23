"""Structure-aware legal chunking with breadcrumbs and bounding boxes.

One chunk is one subsection or clause. Small neighbours in the same section are merged, very
long ones are split at sentence ends with overlap, and no chunk ever crosses a section.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import groupby
from typing import TypedDict

from kaghaz.ingest.clean import Row, strip_markers
from kaghaz.ingest.legal import Position, Unit, parse_units
from kaghaz.ingest.types import BBox

TokenCounter = Callable[[str], int]

_SENTENCE_END = re.compile(r"[.;:!?—–-][\"”’\])]*\s*(?:and|or)?\s*$")
_WORD = re.compile(r"[^\W\d_]{3,}")
_LEVEL_LABELS = (("schedule", ""), ("chapter", "Chapter "), ("part", "Part "), ("division", ""))


class ChunkBox(TypedDict):
    """One highlighted line: page number and ``[x0, y0, x1, y1]`` in PDF points."""

    page: int
    bbox: BBox


@dataclass(frozen=True, slots=True)
class ChunkOptions:
    """Chunk sizes in embedder tokens (body only, breadcrumb excluded)."""

    target_tokens: int = 350
    max_tokens: int = 512
    overlap: float = 0.15
    min_words: int = 6  # shorter chunks are remnants such as "16. ***" or a lone heading


@dataclass(frozen=True, slots=True)
class DocumentInfo:
    """What the chunker needs to know about the document."""

    title: str
    kind: str


@dataclass(frozen=True, slots=True)
class Chunk:
    """A retrievable passage. ``text`` starts with the breadcrumb line."""

    text: str
    hierarchy: dict[str, str]
    page_start: int
    page_end: int
    boxes: list[ChunkBox]
    token_count: int


@dataclass(frozen=True, slots=True)
class _Piece:
    """Rows that will become one chunk, with the first unit's numbering."""

    unit: Unit
    rows: tuple[Row, ...]
    tokens: int


def chunk_document(
    rows: Sequence[Row],
    document: DocumentInfo,
    *,
    count_tokens: TokenCounter,
    options: ChunkOptions | None = None,
) -> list[Chunk]:
    """Chunk cleaned body rows (see :func:`kaghaz.ingest.clean.body_rows`)."""
    opts = options or ChunkOptions()
    units = parse_units(rows, kind=document.kind)
    chunks: list[Chunk] = []
    for _, group in groupby(units, key=lambda u: u.position):
        for piece in _pieces(list(group), count_tokens, opts):
            body = _join_rows(piece.rows)
            if len(_WORD.findall(body)) >= opts.min_words:
                chunks.append(_to_chunk(piece, body, document, count_tokens))
    return chunks


def breadcrumb(document: DocumentInfo, unit: Unit) -> str:
    """``Income Tax Ordinance, 2001 > Chapter X > Part I > Section 114(1): Return of income``."""
    levels = unit.position.levels
    parts = [re.sub(r"\s*\([^)]*\b\d{4}\b[^)]*\)\s*$", "", document.title)]
    for level, label in _LEVEL_LABELS:
        if value := levels.get(level):  # type: ignore[call-overload]  # reason: literal tuple
            named = level == "division" and unit.position.division_title
            title = f": {unit.position.division_title}" if named else ""
            parts.append(_level_text(level, label, value) + title)
    if section := levels.get("section"):
        name = _section_name(document, unit.position)
        sub = f"({unit.subsection})" if unit.subsection else ""
        title = f": {unit.position.section_title}" if unit.position.section_title else ""
        parts.append(f"{name} {section}{sub}{title}")
    return " > ".join(parts)


def _level_text(level: str, label: str, value: str) -> str:
    if level == "schedule":
        return f"{value.capitalize()} Schedule"
    if level == "division":
        return f"Division {value}"
    return f"{label}{value}"


def _section_name(document: DocumentInfo, position: Position) -> str:
    if "schedule" in position.levels:
        return "Paragraph"
    return "Rule" if re.search(r"\bRules\b", document.title) else "Section"


def _pieces(units: list[Unit], count: TokenCounter, opts: ChunkOptions) -> list[_Piece]:
    """Merge small units up to the target size and split oversized ones."""
    out: list[_Piece] = []
    for unit in units:
        tokens = count(_join_rows(unit.rows))
        if tokens > opts.max_tokens:
            out.extend(_split(unit, count, opts))
        elif out and out[-1].tokens + tokens <= opts.target_tokens:
            last = out[-1]
            out[-1] = _Piece(last.unit, (*last.rows, *unit.rows), last.tokens + tokens)
        else:
            out.append(_Piece(unit, unit.rows, tokens))
    return out


def _split(unit: Unit, count: TokenCounter, opts: ChunkOptions) -> list[_Piece]:
    """Cut a long unit into windows that end at a sentence end wherever one exists."""
    sizes = [count(_join_rows([row])) for row in unit.rows]
    ends = [bool(_SENTENCE_END.search(row.text)) for row in unit.rows]
    pieces: list[_Piece] = []
    start = 0
    while start < len(unit.rows):
        stop = _window_end(start, sizes, ends, opts.target_tokens)
        pieces.append(_Piece(unit, unit.rows[start:stop], sum(sizes[start:stop])))
        if stop == len(unit.rows):
            break
        start = _overlap_start(start, stop, sizes, ends, int(opts.target_tokens * opts.overlap))
    return pieces


def _window_end(start: int, sizes: list[int], ends: list[bool], limit: int) -> int:
    """Exclusive end of the window: the last sentence end that fits, else the last row that fits."""
    total, stop, sentence_stop = 0, start, 0
    while stop < len(sizes) and (stop == start or total + sizes[stop] <= limit):
        total += sizes[stop]
        stop += 1
        if ends[stop - 1]:
            sentence_stop = stop
    if stop == len(sizes):
        return stop
    return sentence_stop or stop


def _overlap_start(start: int, stop: int, sizes: list[int], ends: list[bool], budget: int) -> int:
    """Start the next window up to ``budget`` tokens earlier, at the start of a sentence."""
    best, total = stop, 0
    for index in range(stop - 1, start, -1):
        total += sizes[index]
        if total > budget:
            break
        if ends[index - 1]:
            best = index
    return best


def _join_rows(rows: Sequence[Row]) -> str:
    """Rows as readable text: hyphenated breaks closed, amendment markers removed."""
    return strip_markers(re.sub(r"(?<=[a-z])-\s(?=[a-z])", "-", " ".join(r.text for r in rows)))


def _to_chunk(
    piece: _Piece, body: str, document: DocumentInfo, count_tokens: TokenCounter
) -> Chunk:
    unit = piece.unit
    hierarchy: dict[str, str] = dict(unit.position.levels.items())
    if unit.position.section_title:
        hierarchy["section_title"] = unit.position.section_title
    if unit.position.division_title:
        hierarchy["division_title"] = unit.position.division_title
    if unit.subsection:
        hierarchy["subsection"] = unit.subsection
    if unit.clause:
        hierarchy["clause"] = unit.clause
    text = f"{breadcrumb(document, unit)}\n{body}"
    return Chunk(
        text=text,
        hierarchy=hierarchy,
        page_start=piece.rows[0].page_no,
        page_end=piece.rows[-1].page_no,
        boxes=[ChunkBox(page=r.page_no, bbox=r.bbox) for r in piece.rows],
        token_count=count_tokens(text),
    )
