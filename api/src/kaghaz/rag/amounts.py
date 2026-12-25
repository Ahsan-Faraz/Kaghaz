"""Rupee amounts as people type them: "150k", "1 lakh 50 hazar", "ڈیڑھ لاکھ"."""

import re
from decimal import Decimal

from kaghaz.rag.verify import numbers_in

_HALVES = {
    "dedh": "1.5",
    "derh": "1.5",
    "dhai": "2.5",
    "dhaai": "2.5",
    "ڈیڑھ": "1.5",
    "ڈھائی": "2.5",
}
_LARGE = r"crore|karor|کروڑ|lakh|lac|لاکھ|hazaar|hazar|ہزار|thousand|million|ملین"
_HALF = re.compile(rf"\b({'|'.join(_HALVES)})(?=\s+(?:{_LARGE})\b)", re.IGNORECASE)
_K = re.compile(r"(?<=\d)\s?k\b", re.IGNORECASE)
_NUMBER = r"[\d.,]+|[^\W\d]+"
# "1 lakh 50 hazar" is one amount, not two.
_COMPOUND = re.compile(
    rf"(?P<lakhs>(?:{_NUMBER})\s*(?:lakh|lac|لاکھ))\s+(?P<rest>(?:{_NUMBER})\s*(?:hazaar|hazar|thousand|ہزار))\b",
    re.IGNORECASE,
)


def amounts_in(text: str) -> set[Decimal]:
    """Every amount in a text, in rupees. Percentages are left out."""
    plain = _K.sub(" thousand", _HALF.sub(lambda m: _HALVES[m[1].lower()], text))
    found: set[Decimal] = set()

    def add_up(match: re.Match[str]) -> str:
        parts = [_plain_numbers(match[name]) for name in ("lakhs", "rest")]
        if any(len(part) != 1 for part in parts):
            return match[0]
        found.add(sum((part.pop() for part in parts), Decimal(0)))
        return " "

    return _plain_numbers(_COMPOUND.sub(add_up, plain)) | found


def one_amount(quote: str | None, text: str) -> Decimal | None:
    """The amount a model quoted, if it is a single one that the text really contains."""
    quoted = amounts_in(quote or "")
    return quoted.pop() if len(quoted) == 1 and quoted <= amounts_in(text) else None


def _plain_numbers(text: str) -> set[Decimal]:
    numbers = numbers_in(text)
    shares = {n for n in numbers if n.endswith("%")}
    return {Decimal(n) for n in numbers - shares - {s[:-1] for s in shares}}
