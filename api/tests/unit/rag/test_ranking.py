import uuid
from collections.abc import Sequence

import pytest

from kaghaz.rag.hybrid import fuse
from kaghaz.rag.rerank import rerank
from kaghaz.rag.schemas import RetrievedChunk

pytestmark = pytest.mark.unit


def _hit(text: str, score: float = 0.0) -> RetrievedChunk:
    return RetrievedChunk(
        uuid.uuid5(uuid.NAMESPACE_URL, text), uuid.NAMESPACE_URL, "Act", {}, text, 1, 1, score
    )


class LengthReranker:
    """Longer passage, higher score."""

    model_id = "length-test"

    def score(self, question: str, passages: Sequence[str]) -> list[float]:
        return [len(p) / 100 for p in passages]


def test_chunk_found_by_both_searches_beats_one_found_first_by_one() -> None:
    a, b, c = _hit("a"), _hit("b"), _hit("c")

    fused = fuse([[a, b], [c, b]], limit=10)

    assert fused[0].text == "b"
    assert fused[0].score == pytest.approx(2 / 62)
    assert len(fused) == 3


def test_fusion_ignores_raw_score_scales_and_respects_the_limit() -> None:
    fused = fuse([[_hit("a", 0.9)], [_hit("b", 55.0), _hit("a", 40.0)]], limit=1)

    assert [h.text for h in fused] == ["a"]


async def test_reranker_reorders_limits_and_applies_the_threshold() -> None:
    hits = [_hit("x"), _hit("x" * 30), _hit("x" * 20)]

    best = await rerank("q", hits, LengthReranker(), limit=2)
    above = await rerank("q", hits, LengthReranker(), min_score=0.25)

    assert [len(h.text) for h in best] == [30, 20]
    assert [len(h.text) for h in above] == [30]


async def test_reranking_nothing_returns_nothing() -> None:
    assert await rerank("q", [], LengthReranker()) == []
