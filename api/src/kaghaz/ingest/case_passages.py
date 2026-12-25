"""Split a judgment into passages along its numbered paragraphs."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

from kaghaz.ingest.chunk import ChunkBox, ChunkOptions, TokenCounter, pack_units
from kaghaz.ingest.clean import Row
from kaghaz.ingest.legal import Position, Unit

_PARAGRAPH = re.compile(r"^\W{0,2}(\d{1,3})\s?[.)]\s+\D")
_MAX_GAP = 3  # numbers that text recognition may lose between two paragraphs
_FULL_PARAGRAPH = 100  # words; longer ones prove no more
_WORD = re.compile(r"[^\W\d_]{3,}")
_LINE_BREAK_HYPHEN = re.compile(r"(?<=[a-z])-\s(?=[a-z])")


@dataclass(frozen=True, slots=True)
class CasePassage:
    """A few paragraphs. ``text`` starts with the name of the case."""

    text: str
    paragraph: str | None  # number of the first paragraph
    page_start: int
    page_end: int
    boxes: list[ChunkBox]
    token_count: int


def split_judgment(
    rows: Sequence[Row],
    title: str,
    *,
    count_tokens: TokenCounter,
    options: ChunkOptions | None = None,
) -> list[CasePassage]:
    """Passages of a judgment, in reading order.

    Args:
        rows: Rows from :func:`kaghaz.ingest.clean.printed_rows`.
        title: Name of the case, put before every passage so each stands on its own.
        count_tokens: The search model's token counter.
        options: Passage sizes.
    """
    opts = options or ChunkOptions()
    passages = []
    for piece in pack_units(_paragraphs(rows), count_tokens, opts):
        body = _LINE_BREAK_HYPHEN.sub("-", " ".join(row.text for row in piece.rows))
        if len(_WORD.findall(body)) < opts.min_words:
            continue
        text = f"{title}\n{body}"
        passages.append(
            CasePassage(
                text=text,
                paragraph=piece.unit.subsection,
                page_start=piece.rows[0].page_no,
                page_end=piece.rows[-1].page_no,
                boxes=[ChunkBox(page=r.page_no, bbox=r.bbox) for r in piece.rows],
                token_count=count_tokens(text),
            )
        )
    return passages


def _paragraphs(rows: Sequence[Row]) -> list[Unit]:
    if not rows:
        return []
    numbered = _numbering(rows)
    starts = [0, *(at for at, _ in numbered if at), len(rows)]
    names = {at: str(number) for at, number in numbered}
    return [
        Unit(position=Position(), rows=tuple(rows[start:end]), subsection=names.get(start))
        for start, end in pairwise(starts)
    ]


def _numbering(rows: Sequence[Row]) -> list[tuple[int, int]]:
    """Rows that start a paragraph, with its number: the heaviest rising run in the document.

    Lists of parties, quoted sections and case tables are numbered too. A run weighs more the more
    text follows each number, so a few real paragraphs win against a long list of names.
    """
    found = [(at, int(m[1])) for at, row in enumerate(rows) if (m := _PARAGRAPH.match(row.text))]
    ends = [*(at for at, _ in found), len(rows)][1:]
    best: list[int] = []  # weight of the best run that ends here
    before: list[int | None] = []
    for index, ((start, number), end) in enumerate(zip(found, ends, strict=True)):
        options = [(best[i], i) for i in range(index) if 1 <= number - found[i][1] <= _MAX_GAP]
        weight, previous = max(options, default=(0, None), key=lambda o: o[0])
        words = sum(len(row.text.split()) for row in rows[start:end])
        # Squared: 200 lines of 12 words must not outweigh 16 paragraphs.
        best.append(weight + min(words, _FULL_PARAGRAPH) ** 2)
        before.append(previous)
    at = best.index(max(best)) if best else None
    run = []
    while at is not None:
        run.append(found[at])
        at = before[at]
    return run[::-1] if len(run) > 1 else []  # one number is not a numbering


def on_pages(rows: Sequence[Row], pages: Sequence[int] | None) -> list[Row]:
    """Rows on the given pages; all rows when no pages are given."""
    return [row for row in rows if pages is None or row.page_no in pages]
