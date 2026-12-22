"""Read a Finance Act's instructions: which sections and schedules of which law it changes.

Instructions are numbered (1), (2), (3) within the Act's section for each law. Text quoted from
the amended law has its own numbering, so an instruction counts only if it has the wording of
one *and* continues the sequence.
"""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID

_MAX_ITEM_JUMP = 3  # an instruction or two may be lost to OCR
_NUMBER = r"\(?(\d{1,3}[A-Z]{0,4})\)?"
_LAW = re.compile(r"Amendments? (?:of|in|to) the (?P<name>[A-Z][A-Za-z ]+?),? (?P<year>\d{4})")
_ITEM = re.compile(
    r"\((?P<item>\d{1,3})\)\s+(?P<text>(?:in|for|after)\s+(?:the\s+)?(?:omitted\s+)?"
    rf"(?:sections?\s+{_NUMBER.replace('(\\d', '(?:\\d')}|[A-Z][a-z]+\s+Schedule)"
    r"|sections?\s+\d{1,3}[A-Z]{0,4}\s+shall\s+be\s+omitted)",
    re.IGNORECASE,
)
_SECTION = re.compile(rf"sections?\s+{_NUMBER}", re.IGNORECASE)
_NEW_SECTION = re.compile(rf"new\s+sections?\b.{{0,60}}?namely\W+{_NUMBER}[.\s]", re.IGNORECASE)
_SCHEDULE = re.compile(r"the\s+([A-Z][a-z]+)\s+Schedule", re.IGNORECASE)
_SUBPLACE = re.compile(r"\b(?:in|for|after)\s+(Part|Division)\s+([IVXL]+[A-Z]{0,2})\b")


class Action(StrEnum):
    """What an instruction does to a place in the law."""

    AMENDED = "amended"
    INSERTED = "inserted"
    OMITTED = "omitted"


@dataclass(frozen=True, slots=True)
class ActPassage:
    """One chunk of a Finance Act, in document order."""

    chunk_id: UUID
    section_title: str
    text: str  # without the breadcrumb line


@dataclass(frozen=True, slots=True)
class Amendment:
    """One changed place. ``place`` uses the same keys as ``Chunk.hierarchy``."""

    law_code: str
    place: tuple[tuple[str, str], ...]
    action: Action
    chunk_id: UUID


def law_code(title: str) -> str:
    """Stable id of a law, for example ``income-tax-ordinance-2001``."""
    name = title.split(" (", 1)[0]
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def parse_amendments(passages: Sequence[ActPassage]) -> list[Amendment]:
    """All places the Act changes, in order and without repeats."""
    found: dict[Amendment, None] = {}
    law, item, place = None, 0, dict[str, str]()
    for passage in passages:
        named = _LAW.search(passage.section_title)
        code = law_code(f"{named['name']}, {named['year']}") if named else None
        if code != law:
            law, item, place = code, 0, {}
        if law is None:
            continue
        cursor = 0
        for match in _ITEM.finditer(passage.text):
            number = int(match["item"])
            if not item < number <= item + _MAX_ITEM_JUMP:
                continue
            _add(found, law, place, passage.text[cursor : match.start()], passage.chunk_id)
            item, cursor = number, match.start()
            place = {}
            for change in _instruction(match["text"], passage.text[match.start() :]):
                place = dict(change[0])
                found.setdefault(Amendment(law, change[0], change[1], passage.chunk_id))
        _add(found, law, place, passage.text[cursor:], passage.chunk_id)
    return list(found)


def _instruction(head: str, rest: str) -> Iterator[tuple[tuple[tuple[str, str], ...], Action]]:
    schedule = _SCHEDULE.search(head)
    if schedule:
        yield (("schedule", schedule[1].upper()),), Action.AMENDED
        return
    section = _SECTION.search(head)
    if section is None:
        return
    number = section[1].upper()
    if head.lower().startswith("after"):
        new = _NEW_SECTION.search(rest[:400])
        if new:
            yield (("section", new[1].upper()),), Action.INSERTED
    else:
        action = Action.OMITTED if head.lower().startswith("section") else Action.AMENDED
        yield (("section", number),), action


def _add(
    found: dict[Amendment, None], law: str, place: dict[str, str], text: str, chunk_id: UUID
) -> None:
    """Record the parts and divisions named while a schedule instruction is running."""
    if "schedule" not in place:
        return
    for match in _SUBPLACE.finditer(text):
        kind, number = match[1].lower(), match[2]
        if kind == "part":
            place.pop("division", None)
        place[kind] = number
        found.setdefault(Amendment(law, tuple(place.items()), Action.AMENDED, chunk_id))
