"""Claim-level citation verification and refusal decision.

Two independent checks: plain code compares numbers and citations, then a model call compares
meaning. A claim must pass both. Anything missing or unclear counts as unsupported.
"""

import re
from collections.abc import Sequence
from dataclasses import replace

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

_NUMBER = re.compile(
    r"(?P<number>\d+(?:,\d+)*(?:\.\d+)?)"
    r"(?P<percent>\s*(?:%|per\s?cent\b|pct\b|فی\s?صد|fee?\s?sad\b))?",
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
_NUMBER_WORDS = re.compile(
    rf"\b(?:(?P<tens>{'|'.join(_TENS)})(?:[- ](?P<unit>{'|'.join(list(_UNITS)[:9])}))?"
    rf"|(?P<single>{'|'.join(_UNITS)}))\b",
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
    """Numbers in a text, written as digits (any script) or as English words up to 99.

    A percentage also counts as its own item (``5%``), so "5%" is not proven by "section 5".
    """
    plain = "".join(str(int(c)) if c.isdecimal() else c for c in text)
    plain = _NUMBER_WORDS.sub(_word_value, plain)
    found = set()
    for match in _NUMBER.finditer(plain):
        number = _normal(match["number"])
        found |= {number, f"{number}%"} if match["percent"] else {number}
    return found


def _word_value(match: re.Match[str]) -> str:
    if match["single"]:
        return str(_UNITS[match["single"].lower()])
    unit = _UNITS[match["unit"].lower()] if match["unit"] else 0
    return str(_TENS[match["tens"].lower()] + unit)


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
    known |= numbers_in(question)
    for n in claim.citations:
        known |= numbers_in(sources[n - 1].text)
    if missing := sorted(numbers_in(claim.text) - known):
        return f"number not in the cited source: {', '.join(missing)}"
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
