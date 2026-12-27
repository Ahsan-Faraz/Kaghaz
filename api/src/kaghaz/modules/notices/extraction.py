"""Read a masked notice with a model, and check the result with plain code.

The notice is untrusted text. The model can only fill in a form, and code keeps a date, amount,
year or section only if it is printed in the notice, so neither a mistake nor an instruction
hidden in the document can invent one.
"""

import re
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from kaghaz.core.deadlines import calculate_deadline
from kaghaz.core.enums import RiskLevel
from kaghaz.core.types import TaxYear
from kaghaz.llm.adapter import LLM, Usage
from kaghaz.modules.notices.schemas import DraftFields, NoticeFields, NoticeType
from kaghaz.prompts import load_prompt
from kaghaz.rag.generate import as_data, render_sources
from kaghaz.rag.language import Language
from kaghaz.rag.schemas import CheckedClaim, DraftClaim, RetrievedChunk, SearchText
from kaghaz.rag.sections import SECTION
from kaghaz.rag.verify import STANDING, numbers_in, verify_claims

PROMPT_VERSION = 1
EXPLAIN_PROMPT_VERSION = 1
MAX_CHARS = 9_000  # with the form and three sections of law this fits the 8,192-token context
_MAX_TOKENS = 1_000
_QUESTION = (
    "What does this tax notice say, what must the person who received it do and by when, "
    "and what does the law it names say?"
)
_MONTHS = {
    name: number
    for number, name in enumerate(
        ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"),
        start=1,
    )
}
_MONTH = rf"(?P<month>{'|'.join(_MONTHS)})[a-z]*\.?"
_DATES = (
    re.compile(r"\b(?P<day>\d{1,2})\s?[./-]\s?(?P<month>\d{1,2})\s?[./-]\s?(?P<year>\d{4})\b"),
    re.compile(r"\b(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})\b"),
    re.compile(
        rf"\b(?P<day>\d{{1,2}})(?:st|nd|rd|th)?[\s,-]+(?:of\s+)?{_MONTH}[\s,-]+(?P<year>\d{{4}})\b",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\b{_MONTH}\s+(?P<day>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<year>\d{{4}})\b", re.IGNORECASE
    ),
)
_MAX_DAYS = 365
# "within 21 days of the date of this notice". Days for anything else, such as an appeal, are not
# the time to reply.
_DAYS_TO_REPLY = re.compile(
    r"\b(?:with)?in\s+(\d{1,3})\s+days\s+(?:of|from|after)\s+"
    r"(?:(?:the\s+)?(?:date|receipt|service)\s+of\s+)?(?:this|the)\s+(?:notice|letter)\b"
    r"|اس نوٹس کی تاریخ سے (\d{1,3}) دن",
    re.IGNORECASE,
)
_SECTION_NAMED = re.compile(
    r"(?:\b(?:sections?|sec\.?|u/s|dafa+)|دفعہ|دفعات)[^.]{0,30}", re.IGNORECASE
)
_HIGH_AMOUNT = Decimal(1_000_000)
_LARGE_RISK = frozenset({NoticeType.RECOVERY})
_LOW_RISK = frozenset({NoticeType.RETURN_NOT_FILED, NoticeType.INFORMATION_REQUEST})


class DraftExplanation(BaseModel):
    """What the model writes about the notice, before checking."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    claims: list[DraftClaim]


def dates_in(text: str) -> set[date]:
    """Every date printed in a text, day first, in Western or Urdu digits."""
    plain = "".join(str(int(c)) if c.isdecimal() else c for c in text)
    found = set()
    for pattern in _DATES:
        for match in pattern.finditer(plain):
            month = _MONTHS.get(match["month"].lower()) or int(match["month"])
            try:
                found.add(date(int(match["year"]), month, int(match["day"])))
            except ValueError:
                continue
    return found


async def extract_fields(llm: LLM, masked: str) -> tuple[NoticeFields, Usage]:
    """Fill in the form for a notice and drop whatever the notice does not say.

    Args:
        llm: The language model.
        masked: The notice after ``mask_document``; never the original text.

    Returns:
        The checked fields and the cost.
    """
    prompt = load_prompt("notice", PROMPT_VERSION)
    text = masked[:MAX_CHARS]
    draft, usage = await llm.structured(
        DraftFields,
        prompt_id=prompt.prompt_id,
        system=prompt.text,
        user=f'<document id="1">\n{as_data(text)}\n</document>',
        max_tokens=_MAX_TOKENS,
    )
    return check_fields(draft, text), usage


def check_fields(draft: DraftFields, notice: str) -> NoticeFields:
    """Keep only values that are printed in the notice; name the fields that failed."""
    dates, numbers = dates_in(notice), numbers_in(notice)
    failed: list[str] = []

    def confirmed[T](field: str, value: T | None, *, printed: bool) -> T | None:
        if value is not None and not printed:
            failed.append(field)
            return None
        return value

    issued = confirmed("issue_date", draft.issue_date, printed=draft.issue_date in dates)
    deadline = confirmed("deadline", draft.deadline, printed=draft.deadline in dates)
    days = draft.days_allowed or days_to_reply(notice)
    counted = False
    if deadline is None and issued and days and 0 < days <= _MAX_DAYS and str(days) in numbers:
        deadline, counted = calculate_deadline(issued, days), True
        failed = [field for field in failed if field != "deadline"]
    amount = draft.amount_demanded_pkr or None  # the model writes 0 for "none"
    sections = [s for s in map(_section, draft.section_invoked) if s]
    # "176(1)" for a printed "176": the model added detail, but the section is right.
    named = [s if _names_section(notice, s) else s.partition("(")[0] for s in sections]
    printed_sections = [s for s in named if _names_section(notice, s)]
    if len(printed_sections) < len(sections):
        failed.append("section_invoked")
    return NoticeFields(
        notice_type=draft.notice_type,
        law=draft.law,
        issuing_office=draft.issuing_office,
        section_invoked=list(dict.fromkeys(printed_sections)),
        tax_year=confirmed("tax_year", draft.tax_year, printed=str(draft.tax_year) in numbers),
        issue_date=issued,
        deadline=deadline,
        deadline_counted=counted,
        amount_demanded_pkr=confirmed(
            "amount_demanded_pkr", amount, printed=amount is not None and _plain(amount) in numbers
        ),
        required_actions=_supported("required_actions", draft.required_actions, numbers, failed),
        documents_requested=_supported(
            "documents_requested", draft.documents_requested, numbers, failed
        ),
        not_confirmed=failed,
    )


def days_to_reply(notice: str) -> int | None:
    """The number of days a notice gives, for when the model overlooks it.

    None if it prints no such number, or several different ones: code can't tell which one counts.
    """
    found = {int(western or urdu) for western, urdu in _DAYS_TO_REPLY.findall(notice)}
    return found.pop() if len(found) == 1 else None


def sections_printed(text: str) -> list[str]:
    """The words after each "section" in a notice, so that "House 7-E" is not taken for one."""
    return _SECTION_NAMED.findall(text)


def _supported(
    field: str, sentences: Sequence[str], numbers: set[str], failed: list[str]
) -> list[str]:
    """Sentences whose figures are all printed in the notice."""
    kept = [s for s in sentences if numbers_in(s) <= numbers]
    if len(kept) < len(sentences):
        failed.append(field)
    return kept


def _plain(amount: Decimal) -> str:
    text = f"{amount:f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def _section(written: str) -> str | None:
    """Turn "Section 122 (9)" into "122(9)"."""
    match = SECTION.search(written.replace(" ", ""))
    return match[0] if match else None


def _names_section(notice: str, section: str) -> bool:
    """Whether the notice prints this section, not just a longer number that contains it."""
    joined = re.sub(r"\s+\(", "(", notice)
    return bool(re.search(rf"(?<![\w,.]){re.escape(section)}(?!\w)", joined))


def assess_risk(fields: NoticeFields) -> RiskLevel:
    """How serious a notice is, by fixed rules, so the same notice always gets the same level.

    High: tax already due is being recovered, or at least Rs. 1 million is at stake. Low: only a
    return or information is asked for, and no money. Everything else is medium.
    """
    amount = fields.amount_demanded_pkr
    if fields.notice_type in _LARGE_RISK or (amount and amount >= _HIGH_AMOUNT):
        return RiskLevel.HIGH
    if fields.notice_type in _LOW_RISK and not amount:
        return RiskLevel.LOW
    return RiskLevel.MEDIUM


def as_source(masked: str, document_id: UUID) -> RetrievedChunk:
    """The masked notice as a citable passage."""
    return RetrievedChunk(
        chunk_id=document_id,
        document_id=document_id,
        document_title="Notice",
        hierarchy={},
        text=masked[:MAX_CHARS],
        page_start=1,
        page_end=1,
        score=1.0,
    )


async def explain(
    llm: LLM, sources: Sequence[RetrievedChunk], *, language: Language, year: TaxYear
) -> tuple[list[CheckedClaim], Usage]:
    """Explain a notice in plain language; only sentences that pass the citation check are kept.

    Args:
        llm: The language model.
        sources: The masked notice first, then the sections of law it names.
        language: Language to explain in.
        year: Edition of the law among the sources.

    Returns:
        The sentences that stand, in order, and the cost. The list can be empty.
    """
    prompt = load_prompt("explain", EXPLAIN_PROMPT_VERSION)
    documents = render_sources(sources, range(1, len(sources) + 1))
    draft, wrote = await llm.structured(
        DraftExplanation,
        prompt_id=prompt.prompt_id,
        system=prompt.text,
        user=f"{documents}\n\nAnswer language: {language}",
        max_tokens=_MAX_TOKENS,
    )
    checked, verified = await verify_claims(
        llm, draft.claims, sources, search=SearchText(_QUESTION), tax_year=year
    )
    return [claim for claim in checked if claim.verdict in STANDING], wrote + verified
