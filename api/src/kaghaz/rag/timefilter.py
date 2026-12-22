"""Tax-year extraction from questions, and notes about later amendments.

Rules only: every pattern is testable and costs nothing. Vague wording that rules cannot read
falls back to the current tax year, which the answer must then state as an assumption.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.types import FIRST_TAX_YEAR, LAST_TAX_YEAR, TaxYear
from kaghaz.db.models import Chunk, Document
from kaghaz.rag.schemas import RetrievedChunk

_URDU_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
# Years that name a law or an order, and amounts of money: not the year being asked about.
_NOT_A_YEAR = re.compile(
    r"(?<!finance )\b(?:ordinance|act|rules)\b,?\s+(?:19|20)\d{2}\b"
    r"|(?:آرڈیننس|ایکٹ|رولز)\s*(?:19|20)\d{2}\b"
    r"|\bs\.?r\.?o\.?\s*\d+\s*(?:\(\w+\))?\s*/\s*\d{4}"
    r"|(?:\b(?:rs|pkr|rupees)\b\.?|روپے)\s*[\d,]+"
    r"|\b\d[\d,]*\s*(?:rupees|rupay|rupaye|rs\b|pkr|روپے|dollars?|days?|din\b)",
    re.IGNORECASE,
)
_MONTHS = {
    name: number
    for number, names in enumerate(
        (
            "jan january جنوری",
            "feb february فروری",
            "mar march مارچ",
            "apr april اپریل",
            "may مئی",
            "jun june جون",
            "jul july جولائی",
            "aug august اگست",
            "sep sept september ستمبر",
            "oct october اکتوبر",
            "nov november نومبر",
            "dec december دسمبر",
        ),
        start=1,
    )
    for name in names.split()
}
_MONTH_NAMES = "|".join(sorted(_MONTHS, key=len, reverse=True))
_YEAR = re.compile(
    rf"\b(?P<month>{_MONTH_NAMES})\.?,?\s+(?P<month_year>20\d{{2}})"
    r"|\b\d{1,2}[./-](?P<dmy_month>\d{1,2})[./-](?P<dmy_year>20\d{2})\b"
    r"|\b(?P<iso_year>20\d{2})-(?P<iso_month>\d{2})-\d{2}\b"
    r"|\b(?P<first>20\d{2})\s?[-–/]\s?(?P<second>(?:20)?\d{2})\b"
    r"|\bfinance act,?\s+(?P<act>20\d{2})\b"
    r"|\b(?P<plain>20\d{2})\b",
    re.IGNORECASE,
)
_LAST_YEAR = re.compile(
    r"\b(?:last|previous)\s+(?:tax\s+)?year\b|\bpich(?:h)?l[ae]y?\s+(?:tax\s+)?sa+l\b"
    r"|(?:پچھلے|گزشتہ)\s+(?:ٹیکس\s+)?سال",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class TaxYearChoice:
    """The tax year to search, and whether the user named it."""

    year: TaxYear
    assumed: bool
    mentioned: tuple[TaxYear, ...]  # more than one: a comparison


@dataclass(frozen=True, slots=True)
class AmendmentNote:
    """A later Act changed the place a retrieved passage comes from."""

    chunk_id: UUID
    act_chunk_id: UUID
    act_title: str
    act_page: int
    from_tax_year: TaxYear


def find_tax_years(question: str, *, today: date) -> tuple[TaxYear, ...]:
    """Tax years named in an English, Urdu or Roman Urdu question, in order, without repeats.

    A bare year means that tax year. ``2025-26`` is tax year 2026, ``August 2025`` falls in tax
    year 2026, and ``Finance Act 2026`` first applies to tax year 2027.
    """
    text = _NOT_A_YEAR.sub(" ", question.translate(_URDU_DIGITS))
    years = [_tax_year(match) for match in _YEAR.finditer(text)]
    if _LAST_YEAR.search(text):
        years.append(TaxYear.containing(today).value - 1)
    known = (y for y in years if y is not None and FIRST_TAX_YEAR <= y <= LAST_TAX_YEAR)
    return tuple(TaxYear(y) for y in dict.fromkeys(known))


def choose_tax_year(question: str, *, today: date) -> TaxYearChoice:
    """The first year named, or the current tax year marked as an assumption."""
    years = find_tax_years(question, today=today)
    if years:
        return TaxYearChoice(years[0], assumed=False, mentioned=years)
    return TaxYearChoice(TaxYear.containing(today), assumed=True, mentioned=())


def _tax_year(match: re.Match[str]) -> int | None:
    parts = match.groupdict()
    if parts["month"]:
        return _by_month(parts["month_year"], _MONTHS[parts["month"].lower()])
    if parts["dmy_year"]:
        return _by_month(parts["dmy_year"], int(parts["dmy_month"]))
    if parts["iso_year"]:
        return _by_month(parts["iso_year"], int(parts["iso_month"]))
    if parts["first"]:
        first, second = int(parts["first"]), int(parts["second"][-2:])
        return first + 1 if second == (first + 1) % 100 else first
    if parts["act"]:
        return int(parts["act"]) + 1
    return int(parts["plain"])


def _by_month(year: str, month: int) -> int | None:
    try:
        return TaxYear.containing(date(int(year), month, 1)).value
    except ValueError:
        return None


async def amendment_notes(
    session: AsyncSession, chunks: Sequence[RetrievedChunk]
) -> list[AmendmentNote]:
    """What later changed these passages, one note per passage and Act.

    The link is to the section or schedule division, so a note means "this section was
    amended", not that the quoted sentence itself changed.
    """
    wanted = {act_chunk for chunk in chunks for act_chunk in chunk.amended_by}
    if not wanted:
        return []
    stmt = (
        select(Chunk.id, Chunk.document_id, Chunk.page_start, Chunk.tax_year_from, Document.title)
        .join(Document, Document.id == Chunk.document_id)
        .where(Chunk.id.in_(wanted))
        .order_by(Chunk.chunk_no)
    )
    acts = {row.id: row for row in await session.execute(stmt)}
    notes: dict[tuple[UUID, UUID], AmendmentNote] = {}
    for chunk in chunks:
        for act_chunk in chunk.amended_by:
            act = acts.get(act_chunk)
            if act is not None and act.tax_year_from is not None:
                notes.setdefault(
                    (chunk.chunk_id, act.document_id),
                    AmendmentNote(
                        chunk.chunk_id,
                        act.id,
                        act.title,
                        act.page_start,
                        TaxYear(act.tax_year_from),
                    ),
                )
    return list(notes.values())
