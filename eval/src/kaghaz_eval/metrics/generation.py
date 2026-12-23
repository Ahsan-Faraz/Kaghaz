"""Answer metrics that need no judge model: figures, citations, refusals, language.

"Key figures" compares the numbers of the expected answer with the numbers in the shown answer.
It cannot see wrong wording around a right number, so it is a floor check, not full correctness.
The LLM-as-judge score is added once it has been validated against hand labels.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from kaghaz.rag.language import detect_language
from kaghaz.rag.schemas import GroundedAnswer, Verdict
from kaghaz.rag.verify import numbers_in
from kaghaz_eval.schemas import GoldenCase, Passage


@dataclass(frozen=True, slots=True)
class AnswerScore:
    """How one answer did. ``None`` where a check does not apply."""

    refused: bool
    refusal_right: bool
    evidence_found: bool | None  # an expected passage was among the sources
    cites_expected: bool | None  # a shown claim cites an expected passage
    figures_right: bool | None  # every expected figure appears in the answer
    supported_claims: int  # fully; the rest are shown with a condition
    shown_claims: int
    language_right: bool | None


def score_answer(case: GoldenCase, answer: GroundedAnswer) -> AnswerScore:
    """Compare an answer with its golden case."""
    refused = answer.refusal is not None
    expected = {
        n
        for n, source in enumerate(answer.sources, start=1)
        if any(
            _is(passage, source.document_title, source.hierarchy, source.text)
            for passage in case.expected_passages
        )
    }
    shown = " ".join(claim.text for claim in answer.claims)
    figures = numbers_in(" ".join(case.expected_answer))
    answered = not refused and not case.should_refuse
    return AnswerScore(
        refused=refused,
        refusal_right=refused == case.should_refuse,
        evidence_found=None if case.should_refuse else bool(expected),
        cites_expected=any(expected & set(c.citations) for c in answer.claims)
        if answered
        else None,
        figures_right=figures <= numbers_in(shown) if answered and figures else None,
        supported_claims=sum(c.verdict is Verdict.SUPPORTED for c in answer.claims),
        shown_claims=len(answer.claims),
        language_right=detect_language(shown) == case.language if not refused else None,
    )


def _is(passage: Passage, title: str, hierarchy: dict[str, str], text: str) -> bool:
    return passage.matches(title=title, hierarchy=hierarchy, text=text)


def share(
    scores: Iterable[AnswerScore], check: Callable[[AnswerScore], bool | None]
) -> tuple[int, int]:
    """How many answers pass a check, out of those it applies to."""
    results = [result for score in scores if (result := check(score)) is not None]
    return sum(results), len(results)
