"""Salary questions: which fact is asked for, and the figures worked out from the law's table."""

import json
import uuid
from decimal import Decimal

import pytest

from kaghaz.llm.adapter import LLM
from kaghaz.llm.providers.fake import FakeProvider
from kaghaz.rag.amounts import amounts_in, one_amount
from kaghaz.rag.facts import Fact, FactNeeded, SalaryFacts, Topic, next_fact
from kaghaz.rag.salary import can_work_out, decide, may_be_about_salary, read_facts, sources_of
from kaghaz.rag.salary_law import SalaryLaw, lines_with, read_slabs
from kaghaz.rag.schemas import LineBox, RetrievedChunk

pytestmark = pytest.mark.unit
ROWS = (
    "S. No. 1; Taxable Income: Where taxable income does not exceed Rs. 600,000/-; "
    "Rate of Tax: 0%. S. No. 2; Taxable Income: Where taxable income exceeds Rs. 600,000 but does "
    "not exceed Rs. 1,200,000/-; Rate of Tax: 1% of the amount exceeding Rs. 600,000/-.",
    "S. No. 3; Taxable Income: Where taxable income exceeds Rs. 1,200,000/- but does not exceed "
    "Rs. 2,200,000/-; Rate of Tax: Rs. 6,000 + 11% of the amount exceeding Rs. 1,200,000/-. "
    "S. No. 4; Taxable Income: Where taxable income exceeds Rs. 2,200,000/-; Rate of Tax: "
    "Rs. 116,000/- + 20% of the amount exceeding Rs. 2,200,000/-: Provided that ...",
)


def _passage(text: str) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title="Income Tax Ordinance, 2001",
        hierarchy={},
        text=text,
        page_start=1,
        page_end=1,
        score=1.0,
    )


@pytest.fixture
def law() -> SalaryLaw:
    slabs = read_slabs(ROWS)
    assert slabs
    return SalaryLaw(slabs, tuple(_passage(r) for r in ROWS), _passage("(139) ..."))


def _facts(**known: object) -> SalaryFacts:
    start = {"topic": "salary_tax", "salary_amount": 200000, "salary_period": "month"}
    return SalaryFacts.model_validate(start | known)


@pytest.mark.parametrize(
    ("income", "tax"),
    [
        (0, 0),
        (600_000, 0),
        (1_200_000, 6_000),
        (1_800_000, 72_000),
        (2_200_000, 116_000),
        (2_400_000, 156_000),
    ],
)
def test_the_tax_is_the_table_applied_to_the_income(law: SalaryLaw, income: int, tax: int) -> None:
    assert law.tax_on(Decimal(income)) == tax


def test_a_table_that_does_not_add_up_is_not_used() -> None:
    misread = ROWS[1].replace("Rs. 116,000", "Rs. 176,000")

    assert read_slabs([ROWS[0], misread]) is None
    assert read_slabs([ROWS[0]]) is None  # the end of the table is missing
    assert read_slabs(["no table here"]) is None


@pytest.mark.parametrize(
    ("known", "fact"),
    [
        ({"salary_amount": None}, Fact.SALARY_AMOUNT),
        ({"salary_period": None}, Fact.SALARY_PERIOD),
        ({}, Fact.MEDICAL_ALLOWANCE),
        ({"medical_allowance": False}, None),
        ({"medical_allowance": True}, Fact.MEDICAL_COVER),
        ({"medical_allowance": True, "medical_cover": True}, None),
        ({"medical_allowance": True, "medical_cover": False}, Fact.MEDICAL_AMOUNT),
        (
            {"medical_allowance": True, "medical_cover": False, "medical_amount": 9},
            Fact.BASIC_SALARY,
        ),
        ({"salary_amount": 50000}, None),  # no tax either way: nothing to ask
        ({"topic": "medical_allowance_tax"}, Fact.MEDICAL_COVER),
    ],
)
def test_only_a_fact_that_can_change_the_answer_is_asked_for(
    law: SalaryLaw, known: dict[str, object], fact: Fact | None
) -> None:
    assert next_fact(_facts(**known), law.tax_on) == fact


def test_the_exempt_part_is_limited_to_a_tenth_of_basic_salary(law: SalaryLaw) -> None:
    facts = _facts(
        medical_allowance=True, medical_cover=False, medical_amount=20000, basic_salary=100000
    )

    claims = decide(facts, law, language="en", year="2027")

    # 2,400,000 less 120,000 (a tenth of 1,200,000): 116,000 + 20% of 80,000
    assert isinstance(claims, list)
    assert "Rs. 2,400,000 a year is Rs. 132,000 for tax year 2027" in claims[0].text
    assert "Rs. 120,000 a year of your medical allowance" in claims[2].text
    assert "the tax would be Rs. 156,000" in claims[3].text
    cited = {n for claim in claims for n in claim.citations}
    assert max(cited) == len(sources_of(facts, law)) == 3


def test_medical_cover_makes_the_whole_allowance_taxable(law: SalaryLaw) -> None:
    facts = _facts(medical_allowance=True, medical_cover=True)

    claims = decide(facts, law, language="en", year="2027")

    assert isinstance(claims, list)
    assert "is Rs. 156,000" in claims[0].text
    assert any("whole medical allowance is taxed" in c.text for c in claims)


@pytest.mark.parametrize("language", ["en", "ur", "roman_ur"])
@pytest.mark.parametrize("fact", list(Fact))
def test_every_question_exists_in_every_language(law: SalaryLaw, fact: Fact, language) -> None:
    known = {
        "medical_allowance": True,
        "medical_cover": False,
        "medical_amount": 1,
        "basic_salary": 1,
    }
    asked = decide(_facts(**known | {fact.value: None}), law, language=language, year="2027")

    assert isinstance(asked, FactNeeded)
    assert asked.fact is fact
    assert asked.question.endswith(("?", "؟"))
    assert "{" not in asked.question + asked.why


def test_only_the_lines_of_the_rule_are_highlighted() -> None:
    texts = ["(132C) power projects", "(a) any  medical allowance", "not exceeding ten", "or other"]
    lines = [(LineBox(1, (0, n, 9, n + 1)), text) for n, text in enumerate(texts)]

    assert lines_with("medical allowance not exceeding", lines) == [lines[1][0], lines[2][0]]
    assert lines_with("another rule", lines) == []


def test_parts_larger_than_the_salary_are_refused() -> None:
    with pytest.raises(ValueError, match="more than the whole salary"):
        _facts(medical_amount=150000, basic_salary=100000)


def test_a_salary_with_a_surcharge_is_not_worked_out() -> None:
    assert can_work_out(_facts(salary_amount=800000))
    assert not can_work_out(_facts(salary_amount=900000))


@pytest.mark.parametrize(
    ("text", "amounts"),
    [
        ("300k a month", {300000}),
        ("1 lakh 50 hazar", {150000}),
        ("dhai lakh aur 20 hazar", {250000, 20000}),
        ("ڈیڑھ لاکھ روپے", {150000}),
        ("Rs. 1,250,000 and 10% of it", {1250000}),
        ("nothing", set()),
    ],
)
def test_amounts_are_read_as_people_write_them(text: str, amounts: set[int]) -> None:
    assert amounts_in(text) == amounts


def test_an_amount_the_question_does_not_contain_is_dropped() -> None:
    assert one_amount("2 lakh", "Meri salary 2 lakh hai") == 200000
    assert one_amount("3 lakh", "Meri salary 2 lakh hai") is None
    assert one_amount("2 lakh ya 3 lakh", "2 lakh ya 3 lakh") is None


READING = {
    "topic": "salary_tax",
    "salary": None,
    "salary_period": None,
    "medical_allowance": None,
    "medical_allowance_amount": None,
    "basic_salary": None,
    "employer_pays_treatment": None,
}


async def _read(question: str, **reply: object) -> tuple[SalaryFacts | None, int]:
    provider = FakeProvider(lambda _: json.dumps(READING | reply))
    facts, _ = await read_facts(LLM(provider, timeout_seconds=5), question)
    return facts, len(provider.requests)


async def test_a_guessed_period_is_asked_for_instead() -> None:
    question = "My salary is 200,000. How much tax in tax year 2026?"

    facts, _ = await _read(question, salary="200,000", salary_period="year")

    assert facts == SalaryFacts(topic=Topic.SALARY_TAX, salary_amount=Decimal(200000))


@pytest.mark.parametrize(
    ("question", "salary"),
    [
        ("Must an employer deduct tax from salary?", None),
        ("How much tax on 30 lakh salary income in tax year 2027?", "30 lakh"),
        ("My salary leaves a taxable income of Rs. 900,000 a year. How much tax?", "900,000"),
    ],
)
async def test_a_general_question_is_left_alone(question: str, salary: str | None) -> None:
    facts, _ = await _read(question, salary=salary, salary_period="year")

    assert facts is None


async def test_no_model_is_asked_about_other_topics() -> None:
    facts, calls = await _read("What is the sales tax rate?")

    assert (facts, calls) == (None, 0)
    assert may_be_about_salary("Meri tankhwa par tax?")
