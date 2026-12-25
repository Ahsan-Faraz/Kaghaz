"""Detect and mask Pakistani PII locally, before any LLM call.

Fixed-format identifiers (CNIC, IBAN, bank account, phone, email, STRN, NTN, passport) are found
anywhere. Names and addresses are found by their place in a letter and by a small local model (see
``privacy/names.py``), so they are masked in uploaded documents only, not in questions.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from kaghaz.privacy.names import (
    Found,
    NameModel,
    find_names_and_addresses,
    name_parts,
    names_in_running_text,
)

_IDENTIFIERS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]*\w")),
    # Text recognition puts spaces into an address: "name @ mail. com".
    (
        "EMAIL",
        re.compile(
            r"[\w.+-]*[A-Za-z][\w.+-]*\s?@\s?[\w-]+(?:\s?\.\s?[\w-]+)*?"
            r"\s?\.\s?(?:com|net|org|edu|gov|pk)(?:\s?\.\s?pk)?\b",
            re.I,
        ),
    ),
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
    (
        "NTN",
        re.compile(
            r"(?<=ntn)(?P<gap>\W{0,3}(?:no\.?|number|is|hai)?\W{0,3})\d{7,8}(?:\s?-\s?\d)?\b", re.I
        ),
    ),
)


_PLACEHOLDER = re.compile(r"\[[A-Z]+_\d+\]")


@dataclass(frozen=True, slots=True)
class MaskedText:
    """Text that is safe for a model, and what each placeholder stands for."""

    text: str
    values: dict[str, str]  # placeholder -> the value as first printed; never log or send this


class _Masker:
    """Replaces values with numbered placeholders; the same value always gets the same one."""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self._names: dict[tuple[str, str], str] = {}
        self._counts: dict[str, int] = {}

    def placeholder(self, kind: str, value: str) -> str:
        key = (kind, re.sub(r"\W", "", value).casefold())
        if key not in self._names:
            self._counts[kind] = self._counts.get(kind, 0) + 1
            self._names[key] = f"[{kind}_{self._counts[kind]}]"
            self.values[self._names[key]] = value
        return self._names[key]

    def identifiers(self, text: str) -> str:
        for kind, pattern in _IDENTIFIERS:

            def replace(match: re.Match[str], kind: str = kind) -> str:
                gap = match.groupdict().get("gap") or ""
                return gap + self.placeholder(kind, match[0].removeprefix(gap))

            text = pattern.sub(replace, text)
        return text

    def replace_all(self, text: str, found: Sequence[Found]) -> str:
        for item in found:
            text = _replace(text, item.value, self.placeholder(item.kind, item.value))
        for item in found:  # after every full name, so parts never split a longer name
            if item.kind == "NAME":
                for part in name_parts(item.value):
                    text = _replace(text, part, self.placeholder("NAME", item.value))
        return text


def _replace(text: str, value: str, placeholder: str) -> str:
    """Replace whole-word occurrences, in any case, across a line break, outside placeholders."""
    words = r"\s+".join(map(re.escape, value.split()))
    pattern = re.compile(rf"\[[A-Z]+_\d+\]|(?<!\w)(?P<hit>{words})(?!\w)", re.IGNORECASE)
    return pattern.sub(lambda m: placeholder if m["hit"] else m[0], text)


def mask_identifiers(text: str) -> str:
    """Replace identifiers with placeholders such as ``[CNIC_1]``.

    The same value always gets the same placeholder within one text, so the meaning survives.
    Digits typed in Urdu are matched too.

    Args:
        text: Free text from a user.

    Returns:
        The text without identifiers, safe to send to a model.
    """
    return _Masker().identifiers(text)


def identifier_spans(text: str) -> list[tuple[int, int]]:
    """Where identifiers are printed in a line, for hiding them on a page image."""
    spans = []
    for _, pattern in _IDENTIFIERS:
        for match in pattern.finditer(text):
            gap = match.groupdict().get("gap") or ""
            spans.append((match.start() + len(gap), match.end()))
    return sorted(spans)


def mask_document(text: str, model: NameModel | None = None) -> MaskedText:
    """Replace identifiers, names and addresses in an uploaded letter.

    Args:
        text: The letter, one printed line per line.
        model: Finds names in running text. Without it only the rules apply, and a name that has
            no label or title stays visible.

    Returns:
        The masked text for models, and the values to store encrypted.
    """
    masker = _Masker()
    masked = masker.identifiers(text)
    masked = masker.replace_all(masked, find_names_and_addresses(masked))
    if model is not None:
        masked = masker.replace_all(masked, names_in_running_text(masked, model))
    return MaskedText(masked, masker.values)


def unmask(text: str, values: Mapping[str, str]) -> str:
    """Put the original values back, for the tenant that owns the document only.

    Part of a name ("Dear Noreen") comes back as the full name. An address may itself
    contain a placeholder, so values are filled in twice at most.
    """
    for _ in range(2):
        text = _PLACEHOLDER.sub(lambda m: values.get(m[0], m[0]), text)
    return text
