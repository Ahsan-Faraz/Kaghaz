"""PII masking precision and recall."""

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from kaghaz.privacy.pii import MaskedText
from kaghaz_eval.notices import NoticeCase, PiiItem

# Say nothing about who a firm is when left on their own. Deliberately not the product's list.
_GENERIC = frozenset({"traders", "mills", "textile", "foods", "electronics", "logistics", "pvt"})
_GENERIC_ENDINGS = frozenset({"ltd", "private", "limited"})


@dataclass(frozen=True, slots=True)
class MaskingScore:
    """What was hidden in one notice, and what was hidden without need."""

    hidden: Counter[str]
    total: Counter[str]
    leaked: tuple[PiiItem, ...]
    wrongly_masked: tuple[str, ...]
    masked: int

    @property
    def precise(self) -> int:
        """Masked values that really are personal data."""
        return self.masked - len(self.wrongly_masked)


def score_masking(case: NoticeCase, result: MaskedText) -> MaskingScore:
    """Compare a masked notice with its labels.

    Strict on purpose: a name counts as hidden only if none of its words is left, and an address
    only if no part between commas is left.
    """
    leaked = tuple(item for item in case.pii if _is_visible(item, result.text))
    total: Counter[str] = Counter(item.kind for item in case.pii)
    shown: Counter[str] = Counter(item.kind for item in leaked)
    return MaskingScore(
        hidden=total - shown,
        total=total,
        leaked=leaked,
        wrongly_masked=tuple(
            value for value in result.values.values() if not _is_personal(value, case)
        ),
        masked=len(result.values),
    )


def recall(scores: Sequence[MaskingScore], kinds: frozenset[str] | None = None) -> float:
    """Share of labelled values that were hidden."""
    hidden = sum(n for s in scores for kind, n in s.hidden.items() if not kinds or kind in kinds)
    total = sum(n for s in scores for kind, n in s.total.items() if not kinds or kind in kinds)
    return hidden / total if total else 1.0


def precision(scores: Sequence[MaskingScore]) -> float:
    """Share of masked values that are personal data."""
    masked = sum(s.masked for s in scores)
    return sum(s.precise for s in scores) / masked if masked else 1.0


def _is_visible(item: PiiItem, masked: str) -> bool:
    if item.kind == "NAME":
        words = re.findall(r"[^\W\d_]{3,}", item.value)
        ignored = _GENERIC | _GENERIC_ENDINGS
        parts = [item.value, *(w for w in words if w.casefold() not in ignored)]
    elif item.kind == "ADDRESS":
        parts = item.value.split(", ")
    else:
        parts = [item.value]
    return any(re.search(rf"(?<!\w){re.escape(p)}(?!\w)", masked, re.IGNORECASE) for p in parts)


def _is_personal(value: str, case: NoticeCase) -> bool:
    folded = " ".join(value.split()).casefold()
    return any(
        item.value.casefold() in folded or folded in item.value.casefold() for item in case.pii
    )
