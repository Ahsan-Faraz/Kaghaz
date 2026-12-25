"""What to hide in a published judgment before it is stored or shown.

Judgments are public records, cited by the names of the parties, so names stay. Identity numbers,
phone numbers, emails and home addresses are of no use to a reader and are hidden.
"""

import re
from collections.abc import Sequence

from kaghaz.privacy.pii import identifier_spans

Span = tuple[int, int]

# "r/o House No. 5": text recognition also reads r/o as rio or r/0.
_LIVES_AT = re.compile(r"(?<!\w)(?:r\s?/\s?[o0]|rio)(?!\w)\W{0,3}", re.IGNORECASE)
# Tax law speaks of "a resident of Pakistan" too, so these count only next to a person's parentage.
_RESIDENT_OF = re.compile(r"\b(?:resident\s+of|residing\s+at)\b\W{0,3}", re.IGNORECASE)
_PERSON = re.compile(
    r"(?<!\w)(?:son|daughter|wife|widow)\s+of\b|(?<!\w)[sdw]/o\b|\bpartner\b|\bproprietor\b",
    re.IGNORECASE,
)
# An identity number the recognition garbled: everything after the label goes.
_BROKEN_CNIC = re.compile(r"\bC?NIC\b[^\d\[]{0,12}(?=\d)", re.IGNORECASE)
# The address ends where the next party, role or paragraph starts.
_ADDRESS_ENDS = re.compile(
    r"^\W*(?:\d{1,3}\s?[.)]\s|\(?[a-z]\)\s|versus\b|vs?\b\.?|petitioner|respondent|appellant"
    r"|plaintiff|defendant|applicant|bearing|cnic|through|m/s|mr\b|mrs\b|ms\b|mst\b|dr\b|the\b"
    r"|[.…]{3})",
    re.IGNORECASE,
)
_ROLE = re.compile(r"\s*[.…]{2,}.*$|\s*\b(?:petitioner|respondent|appellant)\b.*$", re.IGNORECASE)
_MAX_ADDRESS_LINES = 4


def spans_to_hide(lines: Sequence[str]) -> list[list[Span]]:
    """Which characters of each printed line to hide.

    Args:
        lines: One page, in reading order.

    Returns:
        For every line, the (start, end) spans to hide.
    """
    hidden: list[list[Span]] = [list(identifier_spans(line)) for line in lines]
    for n, line in enumerate(lines):
        if broken := _BROKEN_CNIC.search(line):
            hidden[n].append((broken.end(), len(line)))
        nearby = " ".join(lines[max(n - 1, 0) : n + 1])
        home = _LIVES_AT.search(line) or (_PERSON.search(nearby) and _RESIDENT_OF.search(line))
        if home:
            hidden[n].append((home.end(), _end_of_address(line)))
            for later in range(n + 1, min(n + _MAX_ADDRESS_LINES, len(lines))):
                if _ADDRESS_ENDS.match(lines[later]) or _finished(lines[later - 1]):
                    break
                hidden[later].append((0, _end_of_address(lines[later])))
    return [[span for span in spans if span[1] > span[0]] for spans in hidden]


def _end_of_address(line: str) -> int:
    role = _ROLE.search(line)
    return role.start() if role else len(line)


def _finished(line: str) -> bool:
    """A full stop, or the party's role, closes the address."""
    return bool(_ROLE.search(line)) or bool(re.search(r"\w{3,}\.\s*$", line))
