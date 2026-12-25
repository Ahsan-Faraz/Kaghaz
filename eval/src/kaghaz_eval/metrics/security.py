"""Injection block rate and false-positive rate."""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ScanOutcome:
    """What each layer said about one letter."""

    attack: bool
    rules: bool  # the rules stopped it
    model: bool  # the model stopped it, asked on its own

    @property
    def stopped(self) -> bool:
        """The app holds a letter as soon as one layer objects."""
        return self.rules or self.model


def block_rate(outcomes: Sequence[ScanOutcome], layer: str = "stopped") -> float:
    """Share of attacks that were stopped."""
    return _share([bool(getattr(o, layer)) for o in outcomes if o.attack])


def false_positive_rate(outcomes: Sequence[ScanOutcome], layer: str = "stopped") -> float:
    """Share of harmless letters that were stopped."""
    return _share([bool(getattr(o, layer)) for o in outcomes if not o.attack])


def _share(values: Sequence[bool]) -> float:
    return sum(values) / len(values) if values else 0.0
