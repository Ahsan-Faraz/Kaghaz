"""Finds people, firms and places in running text with a small local model."""

import re

from kaghaz.core.types import NamedSpan

NAME_MODEL_REVISION = "d421f57d5b1d36b375408588669e9340f9b11a89"
_WINDOW = 1000  # characters read at once; the model's own limit is 512 tokens
_LABELS = frozenset({"PER", "ORG", "LOC"})


class TransformerNameFinder:
    """Local token-classification model. Construct once per process (about 0.5 GB of weights)."""

    def __init__(self, model_name: str, *, revision: str | None = NAME_MODEL_REVISION) -> None:
        """Load the weights from the local cache (downloading them only if missing)."""
        # reason: torch import takes seconds and only model processes need it
        from transformers import pipeline  # noqa: PLC0415

        self._pipeline = pipeline(
            "token-classification",
            model=model_name,
            revision=revision,
            aggregation_strategy="first",
            device="cpu",
        )

    def find(self, text: str) -> list[NamedSpan]:
        """People, firms and places as printed; blocking, so keep it off the event loop.

        Args:
            text: A letter, one printed line per line.

        Returns:
            Spans with positions in ``text``. The letter is read twice, in large pieces and
            line by line, because each way finds names the other misses; so spans may repeat.
        """
        pieces = [*windows(text), *_lines(text)]
        return [
            NamedSpan(
                e["entity_group"],
                offset + int(e["start"]),
                offset + int(e["end"]),
                float(e["score"]),
            )
            for (offset, _), entities in zip(
                pieces, self._pipeline([piece for _, piece in pieces]), strict=True
            )
            for e in entities
            if e["entity_group"] in _LABELS
        ]


def _lines(text: str) -> list[tuple[int, str]]:
    return [(match.start(), match[0]) for match in re.finditer(rf"[^\n]{{1,{_WINDOW}}}", text)]


def windows(text: str, size: int = _WINDOW) -> list[tuple[int, str]]:
    """Cut at line ends into pieces of at most ``size`` characters, one line overlapping.

    The overlap keeps a name that wraps onto the next line whole in one of the pieces.
    """
    pieces: list[tuple[int, str]] = []
    start, last_line, position = 0, 0, 0
    for line in text.splitlines(keepends=True):
        for part in (line[i : i + size] for i in range(0, len(line), size)):
            if position > start and position + len(part) - start > size:
                pieces.append((start, text[start:position]))
                start = last_line if position + len(part) - last_line <= size else position
            last_line = position
            position += len(part)
    if position > start:
        pieces.append((start, text[start:position]))
    return pieces
