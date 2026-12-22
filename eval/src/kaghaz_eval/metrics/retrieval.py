"""recall@k, MRR, nDCG@10.

Input is, for every expected passage of a case, the 1-based rank of the first retrieved chunk
that matches it (``None`` if none did). Several chunks matching one passage count once, so
two editions of the same law cannot inflate a score.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

Ranks = Sequence[int | None]


@dataclass(frozen=True, slots=True)
class RetrievalScores:
    """Mean scores over a set of cases."""

    cases: int
    recall_at_5: float
    recall_at_10: float
    mrr: float
    ndcg_at_10: float


def recall_at(ranks: Ranks, k: int) -> float:
    """Share of expected passages found in the top ``k``."""
    return sum(r is not None and r <= k for r in ranks) / len(ranks)


def reciprocal_rank(ranks: Ranks) -> float:
    """1 / rank of the first expected passage found, else 0."""
    found = [r for r in ranks if r is not None]
    return 1 / min(found) if found else 0.0


def ndcg_at(ranks: Ranks, k: int) -> float:
    """Binary-relevance nDCG at ``k``."""
    gain = sum(1 / math.log2(r + 1) for r in ranks if r is not None and r <= k)
    ideal = sum(1 / math.log2(i + 1) for i in range(1, min(len(ranks), k) + 1))
    return gain / ideal


def summarise(cases: Sequence[Ranks]) -> RetrievalScores:
    """Average each metric over cases (every case weighs the same).

    Raises:
        ValueError: If there are no cases.
    """
    if not cases:
        raise ValueError("no cases to score")
    n = len(cases)
    return RetrievalScores(
        cases=n,
        recall_at_5=sum(recall_at(r, 5) for r in cases) / n,
        recall_at_10=sum(recall_at(r, 10) for r in cases) / n,
        mrr=sum(reciprocal_rank(r) for r in cases) / n,
        ndcg_at_10=sum(ndcg_at(r, 10) for r in cases) / n,
    )
