"""When an answer must carry a warning about a court ruling."""

import uuid

import pytest

from kaghaz.core.types import TaxYear
from kaghaz.rag.rulings import RULINGS, rulings_on
from kaghaz.rag.schemas import (
    CheckedClaim,
    GroundedAnswer,
    RefusalReason,
    RetrievedChunk,
    Verdict,
)

pytestmark = pytest.mark.unit
ORDINANCE = "Income Tax Ordinance, 2001 (amended up to 30.06.2024)"


def _chunk(title: str = ORDINANCE, **place: str) -> RetrievedChunk:
    return RetrievedChunk(uuid.uuid4(), uuid.uuid4(), title, place, "text", 1, 1, 0.9)


def _answer(question: str, claim: str | None = None) -> GroundedAnswer:
    claims = (CheckedClaim(claim, (1,), Verdict.SUPPORTED, ""),) if claim else ()
    return GroundedAnswer(
        question=question,
        language="en",
        tax_year=TaxYear(2025),
        tax_year_assumed=False,
        sources=(),
        claims=claims,
        removed=(),
        refusal=None if claim else RefusalReason.NOT_IN_SOURCES,
    )


@pytest.mark.parametrize(
    "question",
    [
        "Do I have to pay tax under section 7E?",
        "I got a 7-E notice",
        "what is section 7 e",
        "7e ka tax dena parega?",
        "section 7(E) for 2023",
        "Is there deemed income on my second plot?",
        "کیا مجھے دفعہ 7E کا ٹیکس دینا ہے؟",
        "سیکشن ۷ ای کیا ہے؟",  # noqa: RUF001
    ],
)
def test_a_question_about_the_section_is_warned_even_without_an_answer(question: str) -> None:
    assert rulings_on(_answer(question), []) == list(RULINGS)


@pytest.mark.parametrize(
    "question",
    [
        "What is section 7 of the Sales Tax Act?",
        "Within 7 e-filing days?",
        "rule 7E of the Seventh Schedule for banks",
        "section 37E",
        "section 7EE",
        "میں نے 7 ای میل بھیجیں",
        "Is rent from property taxed?",
    ],
)
def test_other_questions_are_not_warned(question: str) -> None:
    assert rulings_on(_answer(question), []) == []


def test_an_answer_that_quotes_or_names_the_section_is_warned() -> None:
    asked = "Is property I do not rent out taxed?"
    assert rulings_on(_answer(asked, "Yes, at five percent."), [_chunk(section="7E")])
    assert rulings_on(_answer(asked, "Yes, under section 7E."), [_chunk(section="236C")])


def test_the_same_number_in_a_schedule_or_another_law_is_not_warned() -> None:
    answer = _answer("Tax rate on low cost housing loans?", "Twenty percent.")
    places = [
        _chunk(section="7E", schedule="SEVENTH"),
        _chunk("Sales Tax Act, 1990", section="7E"),
        _chunk(section="7"),
    ]
    assert rulings_on(answer, places) == []


def test_every_ruling_has_its_text_in_every_language() -> None:
    for ruling in RULINGS:
        assert set(ruling.text) == {"en", "ur", "roman_ur"}
        assert all(ruling.section in text for text in ruling.text.values())
