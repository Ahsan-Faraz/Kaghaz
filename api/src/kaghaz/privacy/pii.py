"""Detect and mask Pakistani PII locally, before any LLM call.

Only fixed-format identifiers so far: CNIC, IBAN, bank account, phone, email, STRN, NTN and
passport. Names, addresses
and the reversible map for uploaded notices come with milestone 8.
"""

import re

_IDENTIFIERS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]*\w")),
    ("IBAN", re.compile(r"\bPK\d{2}\s?[A-Z]{4}(?:\s?\d{4}){4}\b", re.IGNORECASE)),
    ("CNIC", re.compile(r"(?<![\d-])\d{5}[- ]?\d{7}[- ]?\d(?![\d-])")),
    ("PHONE", re.compile(r"(?<!\d)(?:\+?92|0092|0)[- ]?3\d{2}[- ]?\d{7}(?!\d)")),
    ("PHONE", re.compile(r"(?<![\d-])(?:\+92|0092|0)[- ]?[2-9]\d{1,2}[- ]\d{7,8}(?![\d-])")),
    (
        "ACCOUNT",
        re.compile(
            r"(?P<gap>(?:\baccount|\ba/c|\bacct|\bkhata|اکاؤنٹ)"
            r"\W{0,3}(?:(?:no|number|num|is|hai|نمبر)\b\W{0,3}){0,3})\d[\d-]{6,22}\d\b",
            re.I,
        ),
    ),
    ("PASSPORT", re.compile(r"(?<![\w-])[A-Z]{2}\d{7}(?![\w-])")),
    ("STRN", re.compile(r"(?<![\d-])\d{2}-\d{2}-\d{4}-\d{3}-\d{2}(?![\d-])")),
    ("NTN", re.compile(r"(?<![\d,.-])\d{7}-\d(?![\d-])")),
    ("NTN", re.compile(r"(?<=ntn)(?P<gap>\W{0,3}(?:no\.?|number|is|hai)?\W{0,3})\d{7,8}\b", re.I)),
)


def mask_identifiers(text: str) -> str:
    """Replace identifiers with placeholders such as ``[CNIC_1]``.

    The same value always gets the same placeholder within one text, so the meaning survives.
    Digits typed in Urdu are matched too.

    Args:
        text: Free text from a user.

    Returns:
        The text without identifiers, safe to send to a model.
    """
    names: dict[tuple[str, str], str] = {}
    counts: dict[str, int] = {}

    for kind, pattern in _IDENTIFIERS:

        def replace(match: re.Match[str], kind: str = kind) -> str:
            gap = match.groupdict().get("gap") or ""
            key = (kind, re.sub(r"\W", "", match[0].removeprefix(gap)).casefold())
            if key not in names:
                counts[kind] = counts.get(kind, 0) + 1
                names[key] = f"[{kind}_{counts[kind]}]"
            return gap + names[key]

        text = pattern.sub(replace, text)
    return text
