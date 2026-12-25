"""BGE reranker v2-m3 holder: score (query, passage) pairs."""

import warnings
from collections.abc import Sequence
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from torch import nn

BGE_RERANKER_REVISION = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
_MAX_TOKENS = 1024
_ENGINE = "onednn"  # 16 s for 50 passages, against 25 s with torch's default engine
PRECISION = "+int8"  # part of the model id: scores differ slightly from the original's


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
    """Local cross-encoder, shrunk to 8-bit numbers. Construct once per process.

    It runs on the CPU, where it was two thirds of the time of an answer. In 8 bits it is about
    twice as fast and finds the right passage as often (DECISIONS.md D-076).
    """

    def __init__(
        self, model_name: str, *, revision: str | None = BGE_RERANKER_REVISION, batch_size: int = 4
    ) -> None:
        """Load the weights from the local cache (downloading them only if missing)."""
        # reason: torch import takes seconds and only model processes need it
        from sentence_transformers import CrossEncoder  # noqa: PLC0415

        self._model = CrossEncoder(
            model_name, revision=revision, device="cpu", max_length=_MAX_TOKENS
        )
        precision = PRECISION if shrink(self._model.model) else ""
        self._batch_size = batch_size
        name = f"{model_name}@{revision[:8]}" if revision else model_name
        self._model_id = f"{name}{precision}"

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


def shrink(model: nn.Module) -> bool:
    """Store the linear layers as 8-bit integers, in place.

    Returns:
        ``False`` if this build of torch cannot run them; the model is then left as it was.
    """
    import torch  # noqa: PLC0415  # reason: see above
    from torch.ao.quantization import (  # noqa: PLC0415
        per_channel_dynamic_qconfig,
        quantize_dynamic,
    )

    if _ENGINE not in torch.backends.quantized.supported_engines:
        return False
    torch.backends.quantized.engine = _ENGINE
    with warnings.catch_warnings():
        # Deprecated in torch in favour of torchao, but still there in the pinned version.
        warnings.simplefilter("ignore", DeprecationWarning)
        warnings.simplefilter("ignore", UserWarning)
        quantize_dynamic(  # type: ignore[no-untyped-call]  # reason: torch has no types for it
            model, {torch.nn.Linear: per_channel_dynamic_qconfig}, inplace=True
        )
    return True
