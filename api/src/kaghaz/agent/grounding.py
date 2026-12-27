"""Is a value the model gives to a tool really stated somewhere, or did it make it up?

A calculation becomes a source of the answer. If its inputs came from the model's memory, a guess
would look like a proven fact.
"""

import re
import unicodedata
from datetime import date

_ONES = [
    *("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"),
    *("ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen"),
    *("eighteen", "nineteen"),
]
_TENS = ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_HUNDRED = 100
_TWENTY = 20


def states_number(number: int, texts: list[str]) -> bool:
    """Whether a number is written in one of the texts, in digits or in English words."""
    said = _plain(" \n ".join(texts))
    words = re.escape(_in_words(number)).replace(r"\ ", r"[\s-]+(?:and\s+)?")
    pattern = rf"(?<![\d,.]){number}(?![\d]|[,.]\d)|(?<![\w-]){words}(?![\w]|-\w)"
    return re.search(pattern, said) is not None


def states_date(day: date, texts: list[str]) -> bool:
    """Whether a day and its year are written in the same text. The month can be in any language."""
    return any(
        re.search(rf"(?<!\d)0?{day.day}(?!\d)", said) and str(day.year) in said
        for said in map(_plain, texts)
    )


def _plain(text: str) -> str:
    """Lower case, with Urdu digits as 0-9."""
    return "".join(
        str(unicodedata.digit(c)) if c.isdigit() and not c.isascii() else c for c in text
    ).casefold()


def _in_words(number: int) -> str:
    if number < _TWENTY:
        return _ONES[number]
    if number < _HUNDRED:
        tens, ones = divmod(number, 10)
        return _TENS[tens - 2] + (f" {_ONES[ones]}" if ones else "")
    hundreds, rest = divmod(number, _HUNDRED)
    return f"{_ONES[hundreds]} hundred" + (f" {_in_words(rest)}" if rest else "")
