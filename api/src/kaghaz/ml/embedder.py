"""BGE-M3 embedder: loaded once per process, batch encode, normalised dense vectors."""

import threading
from collections.abc import Sequence
from typing import Protocol

# Pinned so vectors in the database always come from the same weights.
BGE_M3_REVISION = "5617a9f61b028005a4858fdac845db406aefb181"
_MAX_TOKENS = 1024  # chunks are at most ~600 tokens; the model's own limit is 8192


class Embedder(Protocol):
    """Turns text into unit-length vectors."""

    @property
    def model_id(self) -> str:
        """Identifier stored next to every vector (model and revision)."""
        ...

    def count_tokens(self, text: str) -> int:
        """Number of model tokens in ``text``."""
        ...

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a batch; blocking and CPU-heavy, so keep it off the event loop."""
        ...


class SentenceTransformerEmbedder:
    """Local sentence-transformers model. Construct once per process (about 2.3 GB of weights)."""

    def __init__(
        self, model_name: str, *, revision: str | None = BGE_M3_REVISION, batch_size: int = 16
    ) -> None:
        """Load the weights from the local cache (downloading them only if missing)."""
        # reason: torch import takes seconds and only model processes need it
        from sentence_transformers import SentenceTransformer  # noqa: PLC0415

        self._model = SentenceTransformer(model_name, revision=revision, device="cpu")
        self._model.max_seq_length = _MAX_TOKENS
        self._batch_size = batch_size
        self._lock = threading.Lock()  # a judgment search may run next to a chat question
        self._model_id = f"{model_name}@{revision[:8]}" if revision else model_name

    @property
    def model_id(self) -> str:
        """Model name and short revision."""
        return self._model_id

    def count_tokens(self, text: str) -> int:
        """Tokens without the special start/end markers."""
        return len(self._model.tokenizer.encode(text, add_special_tokens=False))

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Encode to unit vectors, so cosine distance equals ranking by dot product."""
        with self._lock:
            vectors = self._model.encode(
                list(texts),
                batch_size=self._batch_size,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
        return [[float(x) for x in vector] for vector in vectors]
