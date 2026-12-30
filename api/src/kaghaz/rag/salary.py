"""Salary questions: ask for the missing fact first, then work out the figure in code.

The language model only reads the question. What to ask, the tax and the wording are decided by
code from the rate table and the exemption rule of the edition in force, so no figure is ever
written by a model.
"""

import re
from decimal import Decimal
from typing import Literal

import structlog
from pydantic import BaseModel, ConfigDict, ValidationError

from kaghaz.core.errors import UpstreamUnavailableError
from kaghaz.llm.adapter import LLM, Usage
from kaghaz.prompts import load_prompt
from kaghaz.rag.amounts import one_amount
from kaghaz.rag.facts import FactNeeded, Period, SalaryFacts, Topic, next_fact
from kaghaz.rag.generate import as_data
from kaghaz.rag.language import Language
from kaghaz.rag.salary_law import MAX_INCOME, MEDICAL_SHARE, SalaryLaw
from kaghaz.rag.salary_text import ask_for, say
from kaghaz.rag.schemas import CheckedClaim, RetrievedChunk, Verdict

log = structlog.get_logger(__name__)
PROMPT_VERSION = 2
_MAX_TOKENS = 200
# Only questions with one of these words can be about a salary; no model is asked about others.
_SALARY_WORDS = re.compile(
    r"\bsalar(?:y|ies|ied)\b|\btan+kh?w?\w*|\bpay\s?(?:slip|cheque)|\bmy pay\b"
    r"|\bmedical\b|\bmedicines?\b|\bdawa\w*|\bilaa?j\b|\bhospital\b|\btreatment\b|تنخواہ|میڈیکل|طبی|علاج|ہسپتال",
    re.IGNORECASE,
)
# "What slab am I in if I earn 150k" names no salary. Other kinds of income have other rates.
_EARNING = re.compile(r"\bearn(?:s|ing)?\b|\bkama(?:ta|ti|te)\b|کما(?:تا|تی|تے)", re.IGNORECASE)
_NOT_SALARY = re.compile(
    r"business|karobar|freelanc|\bshop|dukaa?n|\brent|kiraya|export|client|commission|dividend"
    r"|profit|munafa|\bfarm|کاروبار|فری لانس|دکان|کرای[ہے]|منافع",
    re.IGNORECASE,
)

_OWN = re.compile(
    r"\b(?:my|i|me|mera|meri|mere|mujhe|mujh|apni|apna)\b|میر[ایے]|مجھے|مجھ|اپنی|اپنے",
    re.IGNORECASE,
)
_TAXABLE_INCOME = re.compile(r"\btaxable\s+(?:income|amount)|قابلِ?\s*ٹیکس", re.IGNORECASE)
_TAX_YEAR = re.compile(r"\btax\s+(?:year|saal|sal)\b|ٹیکس\s+سال", re.IGNORECASE)
_PERIOD_WORDS: dict[Period, re.Pattern[str]] = {
    "month": re.compile(r"month|\bmah\w*|ماہ|مہین", re.IGNORECASE),
    "year": re.compile(r"year|annual|annum|\bsaa?l(?:ana)?\b|سال", re.IGNORECASE),
}


class SalaryReading(BaseModel):
    """What the model finds in the question. Amounts are quotes; code turns them into numbers."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    topic: Literal[
        "salary_tax", "medical_allowance_tax", "medical_cover_tax", "medical_exemption", "other"
    ]
    salary: str | None
    salary_period: Period | None
    medical_allowance: bool | None
    medical_allowance_amount: str | None
    basic_salary: str | None
    employer_pays_treatment: bool | None
    treatment_amount: str | None


def may_be_about_salary(question: str) -> bool:
    """Whether the question has a word that makes it worth reading for salary facts."""
    if _SALARY_WORDS.search(question):
        return True
    return bool(_EARNING.search(question)) and not _NOT_SALARY.search(question)


async def read_facts(llm: LLM, question: str) -> tuple[SalaryFacts | None, Usage]:
    """The salary facts a question states.

    Args:
        llm: The language model.
        question: The question, with identifiers already masked.

    Returns:
        ``None`` if the question is not about the asker's own salary or the model failed: it is
        then answered like any other question. An amount the model did not copy from the question
        is dropped, and asked for.
    """
    if not may_be_about_salary(question):
        return None, Usage()
    prompt = load_prompt("salary", PROMPT_VERSION)
    try:
        reading, usage = await llm.structured(
            SalaryReading,
            prompt_id=prompt.prompt_id,
            system=prompt.text,
            user=f"<question>{as_data(question)}</question>",
            max_tokens=_MAX_TOKENS,
        )
    except UpstreamUnavailableError:
        log.warning("salary_reading_failed")
        return None, Usage()
    if reading.topic == "other":
        return None, usage
    salary = one_amount(reading.salary, question)
    basic = one_amount(reading.basic_salary, question)
    if _is_general(reading, question, has_amount=bool(salary or basic)):
        return None, usage
    allowance = one_amount(reading.medical_allowance_amount, question)
    if salary == basic:  # "my basic salary is 90,000" says nothing about the whole salary
        salary = None
    topic = Topic(reading.topic)
    if topic is Topic.MEDICAL_ALLOWANCE_TAX and allowance and salary and _period(reading, question):
        topic = Topic.SALARY_TAX  # its answer says what the allowance does to the tax
    known = SalaryFacts(
        topic=topic,
        medical_allowance=True if topic is Topic.MEDICAL_ALLOWANCE_TAX else _allowance(reading),
        medical_cover=True if topic is Topic.MEDICAL_COVER_TAX else reading.employer_pays_treatment,
    )
    try:
        amounts = {
            "salary_amount": salary or None,
            "salary_period": _period(reading, question) if salary else None,
            "medical_amount": allowance,
            "basic_salary": basic or None,
            "cover_amount": one_amount(reading.treatment_amount, question) or None,
        }
        return SalaryFacts.model_validate(known.model_dump() | amounts), usage
    except ValidationError:  # the parts are more than the whole: something was misread
        return known, usage


def _is_general(reading: SalaryReading, question: str, *, has_amount: bool) -> bool:
    """A question about the law or an example that the model took for a personal one.

    "Taxable income" is what is left after exemptions, so nothing has to be asked about it.
    """
    if _TAXABLE_INCOME.search(question):
        return True
    if reading.topic == "medical_exemption":
        return not has_amount  # without a salary it is a question about the law
    personal = _OWN.search(question) or _period(reading, question)
    return not personal and reading.employer_pays_treatment is None


def _period(reading: SalaryReading, question: str) -> Period | None:
    """The period, if the question really names it: a guess would be wrong twelvefold."""
    period = reading.salary_period
    text = _TAX_YEAR.sub(" ", question)
    return period if period and _PERIOD_WORDS[period].search(text) else None


def _allowance(reading: SalaryReading) -> bool | None:
    return True if reading.medical_allowance_amount else reading.medical_allowance


def can_work_out(facts: SalaryFacts) -> bool:
    """Whether the salary is in the range where the tax is the rate table and nothing else."""
    return facts.salary_period is None or facts.yearly_salary <= MAX_INCOME


def decide(
    facts: SalaryFacts, law: SalaryLaw, *, language: Language, year: str
) -> FactNeeded | list[CheckedClaim]:
    """The question to ask next, or the finished answer.

    The citations count the passages of :func:`sources_of`.
    """
    missing = next_fact(facts, law.tax_on)
    if missing:
        return ask_for(missing, facts, language)
    if facts.topic is Topic.MEDICAL_ALLOWANCE_TAX:
        names = (
            ("allowance_taxed", "taxed_effect")
            if facts.medical_cover
            else ("allowance_exempt", "cover_effect")
        )
        return [_claim(say(name, language), 1) for name in names]
    if facts.topic is Topic.MEDICAL_COVER_TAX:
        return _cover_claims(facts, language, 1)
    if facts.topic is Topic.MEDICAL_EXEMPTION:
        return [*_limit_claims(facts, language, 1), *_cover_claims(facts, language, 2)]
    return _tax_answer(facts, law, language=language, year=year)


def sources_of(facts: SalaryFacts, law: SalaryLaw) -> list[RetrievedChunk]:
    """The passages the citations of :func:`decide` count."""
    if facts.topic is Topic.MEDICAL_ALLOWANCE_TAX:
        return [law.medical]
    if facts.topic is Topic.MEDICAL_COVER_TAX:
        return [law.treatment]
    if facts.topic is Topic.MEDICAL_EXEMPTION:
        return [law.medical, law.treatment]
    return [*law.table, law.treatment if _only_cover(facts) else law.medical]


def _only_cover(facts: SalaryFacts) -> bool:
    """The employer pays for treatment and there is no allowance."""
    return facts.medical_allowance is False and facts.medical_cover is True


def _cover_claims(facts: SalaryFacts, language: Language, source: int) -> list[CheckedClaim]:
    first = (
        say("cover_exempt_amount", language, amount=facts.cover_amount)
        if facts.cover_amount
        else say("cover_exempt", language)
    )
    others = [say(name, language) for name in ("cover_conditions", "cover_limits")]
    return [_claim(text, source) for text in (first, *others)]


def _limit_claims(facts: SalaryFacts, language: Language, source: int) -> list[CheckedClaim]:
    name = "limit_of_basic" if facts.basic_salary else "limit_if_basic"
    basic = facts.basic_salary or facts.salary_amount or Decimal(0)
    figure = say(name, language, basic=basic, limit=basic * MEDICAL_SHARE)
    return [_claim(say("allowance_limit", language), source), _claim(figure, source)]


def _tax_answer(
    facts: SalaryFacts, law: SalaryLaw, *, language: Language, year: str
) -> list[CheckedClaim]:
    salary = facts.yearly_salary
    exempt = _exempt(facts)
    taxable = salary - exempt
    tax = law.tax_on(taxable)
    slab = law.slab(taxable)
    row, rule = slab.source + 1, len(law.table) + 1
    if tax:
        monthly = (tax / 12).quantize(Decimal(1))
        claims = [
            _claim(say("tax", language, salary=salary, tax=tax, year=year, monthly=monthly), row),
            _claim(
                say(
                    "working",
                    language,
                    fixed=slab.fixed,
                    percent=f"{slab.percent.normalize():f}",
                    taxable=taxable,
                    over=slab.over,
                ),
                row,
            ),
        ]
    else:
        limit = law.slabs[1].over
        claims = [_claim(say("no_tax", language, salary=salary, year=year, limit=limit), 1)]
    if exempt:
        claims.append(_claim(say("exempt", language, exempt=exempt), rule))
        if law.tax_on(salary) != tax:
            other = say("exempt_effect", language, other=law.tax_on(salary))
            claims.append(_claim(other, rule, law.slab(salary).source + 1))
    elif facts.medical_allowance and facts.medical_cover:
        claims.append(_claim(say("allowance_taxed", language), rule))
        claims.append(_claim(say("taxed_effect", language), rule))
    elif _only_cover(facts):
        claims += _cover_claims(facts, language, rule)
    claims.append(_claim(say("assumes", language), 1))
    return claims


def _exempt(facts: SalaryFacts) -> Decimal:
    if facts.medical_allowance is not True or facts.medical_cover is not False:
        return Decimal(0)
    limit = facts.yearly(facts.basic_salary) * MEDICAL_SHARE
    return min(facts.yearly(facts.medical_amount), limit)


def _claim(text: str, *citations: int) -> CheckedClaim:
    return CheckedClaim(text, tuple(sorted(citations)), Verdict.SUPPORTED, "worked out by code")
