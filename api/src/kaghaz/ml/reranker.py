"""BGE reranker v2-m3 holder: score (query, passage) pairs."""

from collections.abc import Sequence
from typing import Protocol

BGE_RERANKER_REVISION = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
_MAX_TOKENS = 1024


class Reranker(Protocol):
    """Scores how well each passage answers a question."""

    @property
    def model_id(self) -> str:
        """Model name and short revision."""
        ...

    def score(self, question: str, passages: Sequence[str]) -> list[float]:
        """Scores in 0..1, in input order; blocking, so keep it off the event loop."""
        ...


class CrossEncoderReranker:
    """Local cross-encoder. Construct once per process (about 2.3 GB of weights)."""

    def __init__(
        self, model_name: str, *, revision: str | None = BGE_RERANKER_REVISION, batch_size: int = 8
    ) -> None:
        """Load the weights from the local cache (downloading them only if missing)."""
        # reason: torch import takes seconds and only model processes need it
        from sentence_transformers import CrossEncoder  # noqa: PLC0415

        self._model = CrossEncoder(
            model_name, revision=revision, device="cpu", max_length=_MAX_TOKENS
        )
        self._batch_size = batch_size
        self._model_id = f"{model_name}@{revision[:8]}" if revision else model_name

    @property
    def model_id(self) -> str:
        """Model name and short revision."""
        return self._model_id

    def score(self, question: str, passages: Sequence[str]) -> list[float]:
        """Relevance probability of each passage."""
        if not passages:
            return []
        scores = self._model.predict(
            [(question, passage) for passage in passages],
            batch_size=self._batch_size,
            show_progress_bar=False,
        )
        return [float(score) for score in scores]
