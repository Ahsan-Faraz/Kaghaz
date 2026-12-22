import uuid

import pytest

from kaghaz.core.types import TaxYear
from kaghaz.rag.schemas import (
    CheckedClaim,
    GroundedAnswer,
    RefusalReason,
    RetrievedChunk,
    Verdict,
)
from kaghaz_eval.metrics.generation import score_answer
from kaghaz_eval.schemas import GoldenCase, Passage

pytestmark = pytest.mark.unit


def _case(*, refuse: bool = False) -> GoldenCase:
    return GoldenCase(
        id="x",
        question="What is the levy?",
        language="en",
        expected_answer=["3% of the value"],
        expected_passages=[]
        if refuse
        else [Passage(law="Synthetic", section="5", contains="is 3%")],
        should_refuse=refuse,
        tags=[],
    )


def _answer(text: str | None, *, cites: int = 1) -> GroundedAnswer:
    sources = tuple(
        RetrievedChunk(uuid.uuid4(), uuid.uuid4(), "Synthetic Act", {"section": s}, t, 1, 1, 1.0)
        for s, t in (("5", "the levy is 3%"), ("6", "other"))
    )
    claims = (CheckedClaim(text, (cites,), Verdict.SUPPORTED, "ok"),) if text else ()
    refusal = None if text else RefusalReason.NOT_IN_SOURCES
    return GroundedAnswer("q", "en", TaxYear(2024), False, sources, claims, (), refusal=refusal)


def test_right_answer_passes_every_check() -> None:
    score = score_answer(_case(), _answer("The levy is 3%."))

    assert (score.refusal_right, score.figures_right, score.cites_expected) == (True, True, True)
    assert score.language_right


def test_wrong_figure_and_wrong_source_are_caught() -> None:
    score = score_answer(_case(), _answer("The levy is 4%.", cites=2))

    assert (score.figures_right, score.cites_expected) == (False, False)


def test_refusing_an_answerable_question_is_wrong_but_not_a_wrong_figure() -> None:
    score = score_answer(_case(), _answer(None))

    assert score.refusal_right is False
    assert score.evidence_found is True
    assert score.figures_right is None


def test_answering_a_question_that_must_be_refused_is_wrong() -> None:
    score = score_answer(_case(refuse=True), _answer("The levy is 3%."))

    assert score.refusal_right is False
    assert score.figures_right is None
