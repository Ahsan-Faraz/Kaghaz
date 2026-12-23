"""Claim-level citation verification and refusal decision.

Two independent checks: plain code compares numbers and citations, then a model call compares
meaning. A claim must pass both. Anything missing or unclear counts as unsupported.
"""

import re
from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from kaghaz.core.types import TaxYear
from kaghaz.llm.adapter import LLM, Usage
from kaghaz.prompts import load_prompt
from kaghaz.rag.generate import as_data, render_sources
from kaghaz.rag.schemas import CheckedClaim, DraftClaim, RetrievedChunk, Verdict

PROMPT_VERSION = 2
MIN_SUPPORTED_SHARE = 0.6
_MAX_TOKENS = 600
_FULL_STOPS = ".\u06d4"  # Latin and Urdu

_SCALES = {
    "thousand": 10**3, "hazaar": 10**3, "hazar": 10**3, "ہزار": 10**3,
    "lakh": 10**5, "lac": 10**5, "لاکھ": 10**5,
    "million": 10**6, "ملین": 10**6,
    "crore": 10**7, "karor": 10**7, "کروڑ": 10**7,
    "billion": 10**9, "arab": 10**9, "ارب": 10**9,
}  # fmt: skip
_NUMBER = re.compile(
    r"(?P<number>\d+(?:,\d+)*(?:\.\d+)?)"
    rf"(?:\s*(?P<scale>{'|'.join(_SCALES)})s?\b"
    r"|(?P<percent>\s*(?:%|per\s?cent\b|pct\b|فی\s?صد|fee?\s?sad\b)))?",
    re.IGNORECASE,
)
_UNITS = {
    word: n
    for n, word in enumerate(
        (
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
            "ten",
            "eleven",
            "twelve",
            "thirteen",
            "fourteen",
            "fifteen",
            "sixteen",
            "seventeen",
            "eighteen",
            "nineteen",
        ),
        start=1,
    )
}
_TENS = {
    word: n * 10
    for n, word in enumerate(
        ("twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"), start=2
    )
}
_DIGIT = "|".join(list(_UNITS)[:9])
_WORD = "|".join((*_TENS, *_UNITS))
_NUMBER_WORDS = re.compile(
    rf"\b(?:(?P<hundreds>{_DIGIT}) hundred(?:(?: and)? (?=(?:{_WORD})\b))?)?"
    rf"(?:(?P<tens>{'|'.join(_TENS)})(?:[- ](?P<unit>{_DIGIT}))?"
    rf"|(?P<single>{'|'.join(_UNITS)}))?\b",
    re.IGNORECASE,
)
# Urdu number words, in both scripts. Some are also English or everyday words ("do", "teen",
# "ek"), so they count only directly before a unit: "teen saal", "پچاس ہزار".
_URDU_UNITS = {
    word: value
    for value, words in {
        1: "ek aik ایک", 2: "do دو", 3: "teen تین", 4: "char chaar چار", 5: "panch paanch پانچ",
        6: "chhe chay cheh چھ چھے", 7: "saat سات", 8: "aath آٹھ", 9: "nau نو", 10: "das دس",
        12: "bara barah بارہ", 15: "pandra pandrah پندرہ", 18: "athara atharah اٹھارہ",
        20: "bees بیس", 25: "pachees پچیس", 30: "tees تیس", 40: "chalees چالیس",
        45: "pentalees پینتالیس", 50: "pachas پچاس", 60: "saath ساٹھ", 70: "sattar ستر",
        80: "assi اسی", 90: "nabbe nawway نوے",
    }.items()
    for word in words.split()
}  # fmt: skip
_URDU_NUMBER = re.compile(
    rf"\b(?P<word>{'|'.join(_URDU_UNITS)})(?=\s+(?:tax\s+|ٹیکس\s+)?(?:{'|'.join(_SCALES)}"
    r"|sa+l(?:on)?|din(?:on)?|ma+h|mahin\w*|haft\w*|fee?\s?sad|percent"
    r"|سال(?:وں)?|دن(?:وں)?|ماہ|مہین\w*|ہفت\w*|فی\s?صد)\b)",
    re.IGNORECASE,
)


class ClaimVerdict(BaseModel):
    """The checking model's opinion on one claim."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    claim: int
    verdict: Verdict
    reason: str


class Verdicts(BaseModel):
    """Opinions on all claims of an answer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    verdicts: list[ClaimVerdict]


def numbers_in(text: str) -> set[str]:
    """Numbers in a text as plain digits, from any script, English or Urdu words, or "5 million".

    A percentage also counts as its own item (``5%``), so "5%" is not proven by "section 5".
    """
    found = set()
    for number, scaled, percent in _numbers(text):
        found |= {number, f"{number}%"} if percent else {scaled}
    return found


def urdu_numbers_as_digits(text: str) -> str:
    """Write Urdu number words before a unit as digits: "do saal" becomes "2 saal"."""
    return _URDU_NUMBER.sub(lambda m: str(_URDU_UNITS[m["word"].lower()]), text)


def _numbers(text: str) -> list[tuple[str, str, bool]]:
    """Each number as written, with its scale word applied, and whether it is a percentage."""
    plain = "".join(str(int(c)) if c.isdecimal() else c for c in text)
    plain = _NUMBER_WORDS.sub(_word_value, plain)
    plain = urdu_numbers_as_digits(plain)
    result = []
    for match in _NUMBER.finditer(plain):
        number = _normal(match["number"])
        factor = _SCALES[match["scale"].lower()] if match["scale"] else 1
        result.append((number, _normal(f"{Decimal(number) * factor:f}"), bool(match["percent"])))
    return result


def _word_value(match: re.Match[str]) -> str:
    if not match[0]:
        return ""
    words = (match["hundreds"], match["tens"], match["unit"], match["single"])
    hundreds, tens, unit, single = (word.lower() if word else None for word in words)
    value = _UNITS[hundreds] * 100 if hundreds else 0
    value += _TENS[tens] if tens else 0
    value += _UNITS[unit] if unit else 0
    value += _UNITS[single] if single else 0
    return str(value)


def _normal(number: str) -> str:
    whole, _, decimals = number.replace(",", "").partition(".")
    decimals = decimals.rstrip("0")
    return f"{int(whole)}.{decimals}" if decimals else str(int(whole))


def code_check(
    claim: DraftClaim, sources: Sequence[RetrievedChunk], *, question: str, tax_year: TaxYear
) -> str | None:
    """Why a claim fails without asking a model, or ``None`` if it may still be right.

    A number that is in none of the cited passages is the most harmful mistake in a tax answer
    and the easiest one to catch. The tax year and the numbers in
    the question are allowed: a claim may repeat them, and the model check still judges it.
    """
    if not claim.citations:
        return "no citation"
    if any(not 1 <= n <= len(sources) for n in claim.citations):
        return "cites a source that does not exist"
    known = {str(tax_year), str(tax_year.value - 1), str(tax_year.value % 100)}
    for text in (question, *(sources[n - 1].text for n in claim.citations)):
        # As written too: in a flattened table the scale word can be far from its number.
        known |= numbers_in(text) | {number for number, _, _ in _numbers(text)}
    missing = set()
    for number, scaled, percent in _numbers(claim.text):
        accepted = {f"{number}%"} if percent else {number, scaled}
        if not accepted & known:
            missing.add(f"{number}%" if percent else scaled)
    if missing:
        return f"number not in the cited source: {', '.join(sorted(missing))}"
    return None


async def verify_claims(
    llm: LLM,
    claims: Sequence[DraftClaim],
    sources: Sequence[RetrievedChunk],
    *,
    question: str,
    tax_year: TaxYear,
) -> tuple[list[CheckedClaim], Usage]:
    """Check every claim against the passages it cites.

    Args:
        llm: The checking model; it sees only the claims and the passages they cite.
        claims: Claims from ``generate_answer``.
        sources: The same passages that were given to the writer.
        question: The masked question; a claim may repeat its numbers.
        tax_year: The year the passages apply to.

    Returns:
        The claims with their verdicts, repeated sentences merged, and the cost of the model call.
    """
    problems = [code_check(c, sources, question=question, tax_year=tax_year) for c in claims]
    open_claims = [n for n, problem in enumerate(problems) if problem is None]
    opinions: dict[int, ClaimVerdict] = {}
    usage = Usage()
    if open_claims:
        context = f"Tax year: {tax_year}\n<question>{as_data(question)}</question>"
        asked = [claims[n] for n in open_claims]
        opinions, usage = await _ask(llm, asked, sources, context)
    checked = []
    for n, (claim, problem) in enumerate(zip(claims, problems, strict=True)):
        opinion = opinions.get(open_claims.index(n) + 1) if problem is None else None
        checked.append(
            CheckedClaim(
                text=claim.text,
                citations=tuple(dict.fromkeys(claim.citations)),
                verdict=opinion.verdict if opinion else Verdict.UNSUPPORTED,
                reason=opinion.reason if opinion else problem or "not checked by the verifier",
            )
        )
    return _merge_repeated(checked), usage


def _merge_repeated(claims: Sequence[CheckedClaim]) -> list[CheckedClaim]:
    """One entry per sentence, keeping only the citations that earned its best verdict.

    Models repeat a fact once per document. Each copy is checked alone, so a wrong citation is
    dropped, but it must not outvote the copy that is proven.
    """
    merged: dict[str, CheckedClaim] = {}
    for claim in claims:
        key = " ".join(claim.text.casefold().split()).rstrip(_FULL_STOPS)
        known = merged.get(key)
        if known is None or _STRICTNESS[claim.verdict] < _STRICTNESS[known.verdict]:
            merged[key] = claim
        elif claim.verdict is known.verdict:
            both = tuple(dict.fromkeys(known.citations + claim.citations))
            merged[key] = replace(known, citations=both)
    return list(merged.values())


async def _ask(
    llm: LLM, claims: Sequence[DraftClaim], sources: Sequence[RetrievedChunk], context: str
) -> tuple[dict[int, ClaimVerdict], Usage]:
    prompt = load_prompt("verify", PROMPT_VERSION)
    cited = sorted({n for claim in claims for n in claim.citations})
    listed = "\n".join(
        f'<claim id="{i}" documents="{", ".join(map(str, claim.citations))}">'
        f"{as_data(claim.text)}</claim>"
        for i, claim in enumerate(claims, start=1)
    )
    reply, usage = await llm.structured(
        Verdicts,
        prompt_id=prompt.prompt_id,
        system=prompt.text,
        user=f"{render_sources(sources, cited)}\n\n{context}\n\n{listed}",
        max_tokens=_MAX_TOKENS,
    )
    opinions: dict[int, ClaimVerdict] = {}
    for opinion in reply.verdicts:
        earlier = opinions.get(opinion.claim)
        if earlier is None or _STRICTNESS[opinion.verdict] > _STRICTNESS[earlier.verdict]:
            opinions[opinion.claim] = opinion  # two opinions on one claim: the stricter counts
    return opinions, usage


_STRICTNESS = {Verdict.SUPPORTED: 0, Verdict.PARTIAL: 1, Verdict.UNSUPPORTED: 2}


def enough_support(claims: Sequence[CheckedClaim]) -> bool:
    """Whether an answer may be shown: at least 60% of its claims, and one, fully supported."""
    supported = sum(claim.verdict is Verdict.SUPPORTED for claim in claims)
    return supported > 0 and supported >= MIN_SUPPORTED_SHARE * len(claims)
