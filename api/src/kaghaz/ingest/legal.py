"""Recognise the numbering of Pakistani statutes, rules and Finance Acts (pure functions).

Sections are accepted only when they look like a heading *and* continue the numbering, so
numbered table rows, HS codes and quoted text of other laws are not mistaken for sections.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from kaghaz.ingest.clean import Row, strip_markers

Level = Literal["chapter", "schedule", "part", "division", "section"]

_ORDINALS = (
    "FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|SEVENTH|EIGHTH|NINTH|TENTH|ELEVENTH|TWELFTH|"
    "THIRTEENTH|FOURTEENTH|FIFTEENTH"
)
_NUMERAL = r"((?:[IVXL]+|\d{1,2})(?:\s?-?\s?[A-Z]{1,3})?)"
_DIVIDERS: dict[Level, re.Pattern[str]] = {
    "chapter": re.compile(rf"^CHAPTER\s*[-–—]?\s*{_NUMERAL}\b", re.IGNORECASE),
    "part": re.compile(rf"^PART\s*[-–—]?\s*{_NUMERAL}\b", re.IGNORECASE),
    "division": re.compile(rf"^DIVISION\s*[-–—]?\s*{_NUMERAL}\b", re.IGNORECASE),
    "schedule": re.compile(rf"^(?:THE\s+)?({_ORDINALS})\s+SCHEDULE\W*$", re.IGNORECASE),
}
_MAX_DIVIDER_WORDS = 12
_BELOW: dict[Level, tuple[Level, ...]] = {
    "schedule": ("chapter", "part", "division", "section"),
    "chapter": ("schedule", "part", "division", "section"),
    "part": ("division", "section"),
    "division": ("section",),
    "section": (),
}
_LEAD = re.compile(r"^[\s\[\]*―‖]+")
_QUOTED = re.compile(r"^[\s\[]*[\"“”―‘']")
_SECTION = re.compile(r"^(\d{1,3}[A-Z]{0,4})\s*\.\s*(\S.*)$")
_TITLE_END = re.compile(r"\s*[.:]\s*[-–—―─]|\s[-–—―─]+\s|[–—―─]|\.\s*\(1\)|\.\s*$|\.\s(?=[A-Z])")
_MAX_TITLE_CHARS = 160
_TITLED = re.compile(r"^[A-Z][^.;]{4,160}\.\s*[-–—―─]")
_OMITTED = re.compile(r"^\W*(?:omitted\W*)?$", re.IGNORECASE)  # "16. ***", "25B. [Omitted.]"
_REST_LEAD = re.compile(r"^[\s*\[\].―–—-]+")
_AMENDS = re.compile(r"^Amendments?\s+(?:of|in|to)\b")
_FIRST_SECTION = re.compile(r"^1\s*\.\s*Short title", re.IGNORECASE)
_SUBSECTION = re.compile(r"^\((\d{1,3}[A-Z]{0,3})\)")
_CLAUSE = re.compile(r"^\(([a-z]{1,4})\)")
_HEAD_SUBSECTION = re.compile(r"[-–—―─.]\s*\((1)\)")
_MAX_NUMBER_JUMP = 25


@dataclass(frozen=True, slots=True)
class Position:
    """Where a piece of text sits in the document's structure."""

    levels: dict[Level, str] = field(default_factory=dict)
    section_title: str | None = None
    division_title: str | None = None  # of schedule divisions: names the tax a rate is for

    def enter(self, level: Level, number: str, title: str | None = None) -> Position:
        """Move to a new division/section, leaving everything nested below it."""
        kept = {k: v for k, v in self.levels.items() if k != level and k not in _BELOW[level]}
        division = self.division_title if level == "section" else None
        return Position(
            levels={**kept, level: number},
            section_title=title if level == "section" else None,
            division_title=title if level == "division" else division,
        )


@dataclass(frozen=True, slots=True)
class Unit:
    """The smallest citable piece: one subsection, clause or heading, with its rows."""

    position: Position
    rows: tuple[Row, ...]
    subsection: str | None = None
    clause: str | None = None


def parse_units(rows: Sequence[Row], *, kind: str) -> list[Unit]:
    """Split cleaned body rows into units, tracking chapter/part/schedule/section."""
    parser = _Parser(quoted_text=kind == "finance_act")
    body = _skip_front_matter(rows)
    for index, row in enumerate(body):
        parser.feed(row, following=body[index + 1 : index + 3])
    return parser.finish()


def _skip_front_matter(rows: Sequence[Row]) -> Sequence[Row]:
    """Start at "1. Short title": anything before it is a cover page or contents list."""
    for index, row in enumerate(rows[: len(rows) // 5]):
        if _FIRST_SECTION.match(_normalise(row.text)) and not row.text.rstrip()[-1:].isdigit():
            start = index
            while start > 0 and _divider(rows[start - 1]) is not None:
                start -= 1
            return rows[start:]
    return rows


def _normalise(text: str) -> str:
    return _LEAD.sub("", strip_markers(text))


def _divider(row: Row) -> tuple[Level, str] | None:
    text = _normalise(row.text)
    if len(text.split()) > _MAX_DIVIDER_WORDS or not (row.is_bold or text.isupper()):
        return None
    if text[:1].islower():  # "... as provided in / the Tenth Schedule." is a citation
        return None
    for level, pattern in _DIVIDERS.items():
        if match := pattern.match(text):
            return level, re.sub(r"\s", "", match.group(1)).upper()
    return None


class _Parser:
    """Row-by-row state machine behind :func:`parse_units`."""

    def __init__(self, *, quoted_text: bool) -> None:
        self._quoted_text = quoted_text  # Finance Acts quote other laws' sections at length
        self._position = Position()
        self._subsection: str | None = None
        self._clause: str | None = None
        self._rows: list[Row] = []
        self._units: list[Unit] = []

    def feed(self, row: Row, *, following: Sequence[Row] = ()) -> None:
        """Consume one row, closing the current unit when a new one starts.

        ``following`` is only used to complete a section title that wraps onto the next rows.
        """
        text = _normalise(row.text)
        quoted = bool(_QUOTED.match(row.text))
        if not (self._quoted_text and quoted) and (divider := _divider(row)):
            self._close()
            title = _division_title(following) if divider[0] == "division" else None
            self._position = self._position.enter(*divider, title)
            self._subsection = self._clause = None
        elif not quoted and (section := self._section(row, text, following)):
            self._close()
            self._position = self._position.enter("section", *section)
            self._subsection = "1" if _HEAD_SUBSECTION.search(text) else None
            self._clause = None
        elif match := _SUBSECTION.match(text):
            self._close()
            self._subsection, self._clause = match.group(1), None
        elif match := _CLAUSE.match(text):
            self._close()
            self._clause = match.group(1)
        self._rows.append(row)

    def finish(self) -> list[Unit]:
        """Close the last unit and return them all."""
        self._close()
        return self._units

    def _close(self) -> None:
        if self._rows:
            self._units.append(
                Unit(self._position, tuple(self._rows), self._subsection, self._clause)
            )
            self._rows = []

    def _section(
        self, row: Row, text: str, following: Sequence[Row]
    ) -> tuple[str, str | None] | None:
        match = _SECTION.match(text)
        if match is None:
            return None
        number, rest = match.group(1), _REST_LEAD.sub("", match.group(2))
        if row.is_bold and _OMITTED.match(rest) and self._continues(number):
            return number, None
        looks_like_heading = (
            bool(_AMENDS.match(rest)) or bool(_TITLED.match(rest))
            if self._quoted_text
            else row.is_bold or bool(_TITLED.match(rest))
        )
        starts_like_text = rest[:1].isalpha() or rest.startswith("(1)")
        if not looks_like_heading or not starts_like_text or not self._continues(number):
            return None
        return number, _title(rest, following)

    def _continues(self, number: str) -> bool:
        """Numbering must move forward (schedules restart their own paragraph numbers)."""
        current = self._position.levels.get("section")
        if current is None:
            return True
        old, new = _leading_int(current), _leading_int(number)
        return old <= new <= old + _MAX_NUMBER_JUMP


def _title(first: str, following: Sequence[Row]) -> str | None:
    """The marginal heading, joined across wrapped rows; ``None`` if it never ends."""
    text = " ".join([first, *(_normalise(row.text) for row in following)])
    match = _TITLE_END.search(text)
    if match is None or not 0 < match.start() <= _MAX_TITLE_CHARS:
        return None
    return text[: match.start()].strip()


def _division_title(following: Sequence[Row]) -> str | None:
    """The bold rows right under "Division IIB", for example "Super Tax on high earning persons"."""
    parts: list[str] = []
    for row in following:
        text = _normalise(row.text)
        if not row.is_bold or not text[:1].isalpha() or (text.isupper() and text == "TABLE"):
            break
        parts.append(text)
    title = " ".join(parts).rstrip(" .:")
    return title if 0 < len(title) <= _MAX_TITLE_CHARS else None


def _leading_int(number: str) -> int:
    match = re.match(r"\d+", number)
    return int(match.group()) if match else 0
