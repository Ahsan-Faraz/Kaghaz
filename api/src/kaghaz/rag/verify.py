"""Claim-level citation verification and refusal decision.

Three steps, and a claim must pass all of them. Plain code compares numbers and citations. A model
quotes the words that decide the claim and says whether they fit it. Plain code then checks the
quote. Anything missing or unclear counts as unsupported.
"""

import re
from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict

from kaghaz.core.types import TaxYear
from kaghaz.llm.adapter import LLM, Usage
from kaghaz.prompts import load_prompt
from kaghaz.rag.generate import as_data, render_sources
from kaghaz.rag.schemas import CheckedClaim, DraftClaim, RetrievedChunk, SearchText, Verdict

PROMPT_VERSION = 4
MIN_SUPPORTED_SHARE = 0.6
_MAX_TOKENS = 1200
_QUOTED_SHARE = 0.8  # of the quoted words must be in the source; models drop a word or two
_WORD_OR_NUMBER = re.compile(r"\w+")
_TAX_YEARS = re.compile(r"tax years?\b[^.;:%]{0,60}", re.IGNORECASE)
_YEAR = re.compile(r"\b20\d\d\b")
_OPEN_RANGE = re.compile(r"onwards?|subsequent|every|on or after", re.IGNORECASE)
_CLOSED_RANGE = re.compile(r"up\s?to|\bto\b|till|between", re.IGNORECASE)
_SECTION_NUMBER = re.compile(
    r"\b(?:sections?|sub-?sections?|rules?|clauses?|s\.?\s?no\.?)\s*\(?\d+\w*|\b\d+(?-i:[A-Z]{1,3})\b|\(\d+\w?\)",
    re.IGNORECASE,
)
_SPLIT_DECIMAL = re.compile(r"(?<=\d\.\d) (?=\d%)")  # "2.7 5%": seen in a scanned circular
_REPEATED_SHARE = 0.5  # of a condition's words: it then says nothing new
_STEM = 4  # letters compared, so "company" matches "companies"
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
    r"|(?P<percent>\s*(?:%|Yo\b|per\s?cent\b|pct\b|فی\s?صد|fee?\s?sad\b)))?",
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
    evidence: str
    subject: Literal["same", "different"]
    fact: Literal["stated", "contradicted", "not_stated"]
    condition: str | None
    applies: Literal["yes", "no", "unknown"]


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
    search: SearchText,
    tax_year: TaxYear,
) -> tuple[list[CheckedClaim], Usage]:
    """Check every claim against the passages it cites.

    Args:
        llm: The checking model; it sees only the claims and the passages they cite.
        claims: Claims from ``generate_answer``.
        sources: The same passages that were given to the writer.
        search: The masked question, whose numbers a claim may repeat, and its English version.
        tax_year: The year the passages apply to.

    Returns:
        The claims with their verdicts, repeated sentences merged, and the cost of the model call.
    """
    question = search.original
    problems = [code_check(c, sources, question=question, tax_year=tax_year) for c in claims]
    open_claims = [n for n, problem in enumerate(problems) if problem is None]
    opinions: dict[int, ClaimVerdict] = {}
    usage = Usage()
    if open_claims:
        context = f"Tax year: {tax_year}\n<question>{as_data(question)}</question>"
        if search.english:
            context += f"\n<question_in_english>{as_data(search.english)}</question_in_english>"
        asked = [claims[n] for n in open_claims]
        opinions, usage = await _ask(llm, asked, sources, context)
    by_claim = {open_claims[number - 1]: opinion for number, opinion in opinions.items()}
    checked = [
        _judge(claim, problem, by_claim.get(n), sources, search=search, tax_year=tax_year)
        for n, (claim, problem) in enumerate(zip(claims, problems, strict=True))
    ]
    return _merge_repeated(checked), usage


def _judge(
    claim: DraftClaim,
    problem: str | None,
    opinion: ClaimVerdict | None,
    sources: Sequence[RetrievedChunk],
    *,
    search: SearchText,
    tax_year: TaxYear,
) -> CheckedClaim:
    """Combine the code checks and the model's opinion, so the model alone never decides."""
    condition = None
    if opinion is None:
        verdict, reason = Verdict.UNSUPPORTED, problem or "not checked by the verifier"
    elif failed := quote_check(
        claim, opinion, sources, question=search.original, tax_year=tax_year
    ):
        verdict = Verdict.OFF_TOPIC if _off_topic(opinion) else Verdict.UNSUPPORTED
        reason = failed
    else:
        condition = _condition(claim, opinion, sources, search, tax_year)
        verdict, reason = Verdict.PARTIAL if condition else Verdict.SUPPORTED, opinion.evidence
    text = claim.text
    if opinion and verdict in STANDING:
        text = _with_percent_signs(text, opinion.evidence, question=search.original)
    return CheckedClaim(
        text=text,
        citations=tuple(dict.fromkeys(claim.citations)),
        verdict=verdict,
        reason=reason,
        condition=condition,
    )


def quote_check(
    claim: DraftClaim,
    opinion: ClaimVerdict,
    sources: Sequence[RetrievedChunk],
    *,
    question: str,
    tax_year: TaxYear,
) -> str | None:
    """Why a claim fails after the model's opinion, or ``None`` if it stands.

    The model quotes well but sometimes calls a claim right although its own quote shows another
    figure, so figures are compared again, this time with the few words that matter.
    """
    if reason := _off_topic(opinion):
        return reason
    if opinion.fact != "stated":
        return f"{opinion.fact.replace('_', ' ')}: {opinion.evidence}"
    words = set(_WORD_OR_NUMBER.findall(opinion.evidence.casefold()))
    cited = " ".join(sources[n - 1].text for n in claim.citations).casefold()
    known = set(_WORD_OR_NUMBER.findall(cited))
    if not words or len(words & known) < _QUOTED_SHARE * len(words):
        return "the quoted evidence is not in the cited source"
    gives_rate = any(percent for _, _, percent in _numbers(claim.text))
    if gives_rate and _is_for_another_year(opinion.evidence, tax_year):
        return f"for another tax year: {opinion.evidence}"
    if _other_figure(claim.text, opinion.evidence, question):
        return f"another figure than the source: {opinion.evidence}"
    return None


def _has_limit(opinion: ClaimVerdict) -> bool:
    """Whether the model named a limit; sometimes it writes the word "null" instead of nothing."""
    return (opinion.condition or "").strip(" .").casefold() not in ("", "null", "none")


def _off_topic(opinion: ClaimVerdict) -> str | None:
    """Why a rule does not answer the question: another subject, or a limit that shuts it out.

    "Other than fertilizers: 0.1%" is about the right tax, but not for a fertilizer dealer.
    """
    if opinion.subject != "same":
        return f"about something else than the question: {opinion.evidence}"
    if _has_limit(opinion) and opinion.applies == "no":
        return f"limited to another case ({opinion.condition}): {opinion.evidence}"
    return None


def _with_percent_signs(claim: str, evidence: str, *, question: str) -> str:
    """Put back the % sign the writer lost, mostly in Urdu: "the rate is 18" for a quoted 18%.

    Only where the quote has the number as a percentage and in no other way, and the question
    does not contain it.
    """
    quoted = _numbers(evidence)
    rates = {number for number, _, percent in quoted if percent}
    rates -= {number for number, _, percent in quoted if not percent}
    rates -= {number for number, _, _ in _numbers(question)}

    def add_sign(match: re.Match[str]) -> str:
        bare = not (match["percent"] or match["scale"])
        return f"{match[0]}%" if bare and _normal(match["number"]) in rates else match[0]

    return _NUMBER.sub(add_sign, claim)


def _is_for_another_year(evidence: str, tax_year: TaxYear) -> bool:
    """Whether a quote names tax years and the one asked about is not among them."""
    named = _TAX_YEARS.findall(evidence)
    years = [int(year) for text in named for year in _YEAR.findall(text)]
    if not years or tax_year.value in years:
        return False
    is_range = _OPEN_RANGE.search(evidence) or (
        _CLOSED_RANGE.search(evidence) and tax_year.value < max(years)
    )
    return not (is_range and tax_year.value > min(years))


def _other_figure(claim: str, evidence: str, question: str) -> bool:
    """Whether a claim and the quote both give a rate (or both an amount), but not the same.

    A quote without a comparable figure proves nothing either way: ``code_check`` has already
    found the claim's figures in the cited passage.
    """
    evidence += " " + _SPLIT_DECIMAL.sub("", evidence)
    for percent in (True, False):
        asked, claimed, quoted = (
            {
                value
                for number, scaled, is_percent in _numbers(_SECTION_NUMBER.sub(" ", text))
                if is_percent is percent
                # As written too: in a flattened table the scale word can be far away.
                for value in (number, scaled)
            }
            for text in (question, claim, evidence)
        )
        if claimed - asked and quoted:
            return not claimed & quoted
    return False


def _condition(
    claim: DraftClaim,
    opinion: ClaimVerdict,
    sources: Sequence[RetrievedChunk],
    search: SearchText,
    tax_year: TaxYear,
) -> str | None:
    """The limit to show next to a claim; the law's own words if the model changed a number.

    The model writes a limit for almost every claim. One that only repeats the question ("only for
    banking companies") tells the reader nothing, so it is dropped. So is another tax year, unless
    the claim's proof depends on it (see ``_holds_without_years``).
    """
    if not opinion.condition or not _has_limit(opinion):
        return None
    if _is_for_another_year(opinion.condition, tax_year) and _holds_without_years(
        claim, opinion, sources
    ):
        return None
    said = f"{search.original} {search.english or ''} {claim.text}"
    words = _content_words(opinion.condition)
    repeated = len(words & _content_words(said)) >= _REPEATED_SHARE * len(words)
    if repeated and _figures(opinion.condition) <= _figures(said):
        return None
    cited = " ".join(sources[n - 1].text for n in claim.citations)
    return opinion.condition if _figures(opinion.condition) <= _figures(cited) else opinion.evidence


def _holds_without_years(
    claim: DraftClaim, opinion: ClaimVerdict, sources: Sequence[RetrievedChunk]
) -> bool:
    """Whether a claim is proven without the years its limit names.

    The model invents such years, or takes them from a sample form in the rules that is filled in
    for one year. The limit is real only if no cited passage gives the claim's figures without it.
    """
    years = _years(opinion.condition or "")
    if not years & _years(opinion.evidence):
        return True
    figures = _figures(claim.text)
    passages = [sources[n - 1].text for n in claim.citations]
    return bool(figures) and any(
        figures <= _figures(text) and not years & _years(text) for text in passages
    )


def _years(text: str) -> set[str]:
    return set(_YEAR.findall(text))


def _content_words(text: str) -> set[str]:
    return {w[:_STEM] for w in _WORD_OR_NUMBER.findall(text.casefold()) if len(w) >= _STEM}


def _figures(text: str) -> set[str]:
    return {f"{n}%" if percent else scaled for n, scaled, percent in _numbers(text)}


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
        if not 1 <= opinion.claim <= len(claims):
            continue
        earlier = opinions.get(opinion.claim)
        if earlier is None or _accepts(earlier):  # two opinions on one claim: a rejection counts
            opinions[opinion.claim] = opinion
    return opinions, usage


def _accepts(opinion: ClaimVerdict) -> bool:
    return opinion.subject == "same" and opinion.fact == "stated"


STANDING = (Verdict.SUPPORTED, Verdict.PARTIAL)
_STRICTNESS = {
    Verdict.SUPPORTED: 0,
    Verdict.PARTIAL: 1,
    Verdict.UNSUPPORTED: 2,
    Verdict.OFF_TOPIC: 3,
}


def enough_support(claims: Sequence[CheckedClaim]) -> bool:
    """Whether an answer may be shown: at least one claim, and 60% of them, stand.

    A partial claim stands: its fact is proven, and its condition is shown with it. An off-topic
    claim is dropped without counting: it says nothing about whether the others are right.
    """
    standing = sum(claim.verdict in STANDING for claim in claims)
    on_topic = sum(claim.verdict is not Verdict.OFF_TOPIC for claim in claims)
    return standing > 0 and standing >= MIN_SUPPORTED_SHARE * on_topic
