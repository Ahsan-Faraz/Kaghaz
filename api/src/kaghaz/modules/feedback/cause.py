"""Work out which stage made an answer wrong. Plain rules, no model: a reviewer has the last word.

The stages are checked in the order the data flows: is the stored law right, was the right
edition used, was the passage found? If all three are yes, the writing failed. The edition comes
before the search because a search in the wrong edition can never find the right passage.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from kaghaz.core.enums import FailedStage

_QUOTES = str.maketrans("“”„‘’", '"""\'\'')


@dataclass(frozen=True, slots=True)
class Evidence:
    """What is known once the reviewer has pointed at the words in the law."""

    used_year: int
    right_year: int
    should_refuse: bool
    in_right_edition: bool  # the words are in the stored law of the right year
    was_found: bool  # the words were in a passage the model was given


def find_quote(text: str, quote: str) -> str | None:
    """The stretch of ``text`` that says ``quote``, whatever its line breaks, case and quotes.

    Returns:
        The words exactly as stored, or ``None``.
    """
    words = [re.escape(w) for w in quote.translate(_QUOTES).split()]
    if not words:
        return None
    # Every quotation mark is one character, so positions stay the same.
    match = re.search(r"\s+".join(words), text.translate(_QUOTES), re.IGNORECASE)
    return text[match.start() : match.end()] if match else None


def was_shown(passages: Sequence[str], quote: str) -> bool:
    """Whether the model was given the words."""
    return any(find_quote(text, quote) for text in passages)


def suggest_cause(evidence: Evidence) -> tuple[FailedStage, str]:
    """The first stage that failed, with a reason a reviewer can check."""
    if evidence.should_refuse:
        return (
            FailedStage.WRITING,
            "The law doesn't cover this, so Kaghaz should have said it had no answer.",
        )
    if not evidence.in_right_edition:
        return (
            FailedStage.SOURCE_DATA,
            f"These words aren't in the stored law for tax year {evidence.right_year}. "
            "Check that they're copied exactly; if they are, the stored law is wrong.",
        )
    if evidence.used_year != evidence.right_year:
        return (
            FailedStage.TAX_YEAR,
            f"Kaghaz used the law for tax year {evidence.used_year}, not {evidence.right_year}.",
        )
    if not evidence.was_found:
        return (
            FailedStage.SEARCH,
            "The stored law has these words, but the search didn't bring up that passage.",
        )
    return (
        FailedStage.WRITING,
        "Kaghaz had the right passage in front of it and still wrote the wrong answer.",
    )
