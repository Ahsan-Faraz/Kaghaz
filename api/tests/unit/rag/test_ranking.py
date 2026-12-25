import uuid
from collections.abc import Sequence

import pytest

from kaghaz.rag import hybrid
from kaghaz.rag.hybrid import fuse, search_candidates
from kaghaz.rag.rerank import rerank
from kaghaz.rag.retrieve import section_numbers
from kaghaz.rag.schemas import RetrievedChunk, SearchText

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


class OneNumberEmbedder:
    """The same vector for every text."""

    model_id = "one-number-test"

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [[1.0] for _ in texts]


def test_chunk_found_by_both_searches_beats_one_found_first_by_one() -> None:
    a, b, c = _hit("a"), _hit("b"), _hit("c")

    fused = fuse([[a, b], [c, b]], limit=10)

    assert fused[0].text == "b"
    assert fused[0].score == pytest.approx(2 / 62)
    assert len(fused) == 3


def test_fusion_ignores_raw_score_scales_and_respects_the_limit() -> None:
    fused = fuse([[_hit("a", 0.9)], [_hit("b", 55.0), _hit("a", 40.0)]], limit=1)

    assert [h.text for h in fused] == ["a"]


async def test_a_short_list_is_still_chosen_from_deep_rankings(monkeypatch) -> None:
    asked: list[int] = []

    async def rankings(*_args, candidates: int, **_kwargs) -> list[list[RetrievedChunk]]:
        asked.append(candidates)
        first = [_hit(f"a{n}") for n in range(candidates - 1)]
        second = [_hit(f"b{n}") for n in range(candidates - 1)]
        return [[*first, _hit("both")], [*second, _hit("both")]]

    monkeypatch.setattr(hybrid, "_rankings", rankings)

    found = await search_candidates(None, SearchText("q"), OneNumberEmbedder(), limit=3)

    assert asked == [hybrid.SEARCH_DEPTH]
    assert len(found) == 3
    assert found[0].text == "both"


async def test_reranker_reorders_limits_and_applies_the_threshold() -> None:
    hits = [_hit("x"), _hit("x" * 30), _hit("x" * 20)]

    best = await rerank("q", hits, LengthReranker(), limit=2)
    above = await rerank("q", hits, LengthReranker(), min_score=0.25)

    assert [len(h.text) for h in best] == [30, 20]
    assert [len(h.text) for h in above] == [30]


async def test_reranking_nothing_returns_nothing() -> None:
    assert await rerank("q", [], LengthReranker()) == []


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("What does section 114(1) say?", ["114"]),
        ("Notice u/s 122 and Sec. 236k", ["122", "236K"]),
        ("rule 44 aur dafa 114, section 114", ["44", "114"]),
        ("دفعہ 114 کیا ہے؟", ["114"]),
        ("Is the tax 114 rupees in 2026?", []),
        ("the intersection 5 road", []),
    ],
)
def test_section_numbers_are_read_only_after_a_section_word(question, expected) -> None:
    assert section_numbers(question) == expected
