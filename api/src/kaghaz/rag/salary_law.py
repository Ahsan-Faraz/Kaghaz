"""The two provisions a salary answer rests on, read from the edition in force."""

import re
from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.types import TaxYear
from kaghaz.db.models import Chunk, Document, PageLine
from kaghaz.rag.retrieve import to_result, within
from kaghaz.rag.schemas import LineBox, RetrievedChunk, SearchScope

_LAW = "Income Tax Ordinance, 2001"
_SALARY_TABLE = "under the head “salary” exceeds seventy-five per cent of his taxable income"
# Second Schedule, Part I, clause (139): the exact words the answers rely on.
_MEDICAL_RULE = (
    "medical allowance received by an employee not exceeding ten per cent of the basic salary "
    "of the employee if free medical treatment or hospitalization or reimbursement of medical "
    "or hospitalization charges is not provided for in the terms of employment"
)
# The same clause, for treatment itself instead of an allowance.
_TREATMENT_RULE = (
    "The benefit represented by free provision to the employee of medical treatment or "
    "hospitalization or both by an employer or the reimbursement received by the employee of the "
    "medical charges or hospital charges or both paid by him, where such provision or "
    "reimbursement is in accordance with the terms of employment: Provided that National Tax "
    "Number of the hospital or clinic, as the case may be, is given and the employer also "
    "certifies and attests the medical or hospital bills to which this clause applies"
)
MEDICAL_SHARE = Decimal("0.10")
# Above this a surcharge applies in some years, which is not worked out here.
MAX_INCOME = Decimal(10_000_000)

_AMOUNT = r"Rs\.?\s*(?P<{}>[\d,]+)(?:/-?)?"
_ROW = re.compile(
    r"Where taxable income (?:does not exceed " + _AMOUNT.format("first") + r"|exceeds "
    + _AMOUNT.format("over")
    + r"(?: but does not exceed "
    + _AMOUNT.format("to")
    + r")?); Rate of Tax: (?:(?:Rs\.?\s*)?0%?(?=\.)|(?:"
    + _AMOUNT.format("fixed")
    + r" \+ )?(?P<rate>\d+(?:\.\d+)?)% of the amount exceeding "
    + _AMOUNT.format("above")
    + r")"
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class Slab:
    """One row of the rate table."""

    over: Decimal
    fixed: Decimal
    percent: Decimal
    source: int  # position of the passage in ``SalaryLaw.table``


@dataclass(frozen=True, slots=True)
class SalaryLaw:
    """What the law of one tax year says about salaries."""

    slabs: tuple[Slab, ...]
    table: tuple[RetrievedChunk, ...]
    medical: RetrievedChunk
    treatment: RetrievedChunk

    def slab(self, income: Decimal) -> Slab:
        """The row for a yearly taxable income."""
        return next((s for s in reversed(self.slabs) if income > s.over), self.slabs[0])

    def tax_on(self, income: Decimal) -> Decimal:
        """The income tax for the year, in whole rupees."""
        slab = self.slab(income)
        tax = slab.fixed + (income - slab.over) * slab.percent / 100
        return tax.quantize(Decimal(1), ROUND_HALF_UP)


async def find_salary_law(session: AsyncSession, year: TaxYear) -> SalaryLaw | None:
    """The rate table and the medical rules in force for a year.

    Returns:
        ``None`` if any of them is missing, worded differently or misread: then no figure may be
        worked out from it.
    """
    scope = within(SearchScope(tax_year=year, public_only=True))
    stmt = (
        select(Chunk, Document.title)
        .join(Document, Document.id == Chunk.document_id)
        .where(Document.title.startswith(_LAW), *scope)
        .order_by(Chunk.chunk_no)
    )
    first = (await session.execute(stmt.where(Chunk.text.contains(_SALARY_TABLE)))).first()
    rule = (await session.execute(stmt.where(Chunk.text.contains(_MEDICAL_RULE)))).first()
    treated = (await session.execute(stmt.where(Chunk.text.contains(_TREATMENT_RULE)))).first()
    if first is None or rule is None or treated is None:
        return None
    # A long table goes on in the next passage.
    following = stmt.where(
        Chunk.document_id == first[0].document_id, Chunk.chunk_no == first[0].chunk_no + 1
    )
    after = (await session.execute(following)).first()
    table = [to_result(row[0], row[1], 1.0) for row in (first, after) if row is not None]
    slabs = read_slabs([passage.text for passage in table])
    if slabs is None:
        return None
    used = max(slab.source for slab in slabs) + 1
    medical = await _only(session, _MEDICAL_RULE, to_result(rule[0], rule[1], 1.0))
    treatment = await _only(session, _TREATMENT_RULE, to_result(treated[0], treated[1], 1.0))
    return SalaryLaw(slabs, tuple(table[:used]), medical, treatment)


async def _only(session: AsyncSession, rule: str, passage: RetrievedChunk) -> RetrievedChunk:
    """Mark just the lines of a medical rule: its passage starts with unrelated clauses."""
    stmt = (
        select(PageLine.page_no, PageLine.bbox, PageLine.text)
        .where(
            PageLine.document_id == passage.document_id,
            PageLine.page_no.between(passage.page_start, passage.page_end),
        )
        .order_by(PageLine.page_no, PageLine.line_no)
    )
    known = {(b.page, _rounded(b.bbox)) for b in passage.line_boxes}
    lines = [
        (LineBox(page, (bbox[0], bbox[1], bbox[2], bbox[3])), text)
        for page, bbox, text in (await session.execute(stmt)).all()
        if (page, _rounded(bbox)) in known  # leaves out the footnotes
    ]
    marked = lines_with(rule, lines)
    if not marked:
        return passage
    pages = [box.page for box in marked]
    return replace(passage, line_boxes=tuple(marked), page_start=min(pages), page_end=max(pages))


def lines_with(phrase: str, lines: Sequence[tuple[LineBox, str]]) -> list[LineBox]:
    """The printed lines a phrase runs over; empty if it is not there."""
    printed = ""
    ends = []
    for _, text in lines:
        printed += " ".join(text.split()) + " "
        ends.append(len(printed))
    start = printed.find(phrase)
    if start < 0:
        return []
    first, last = bisect_right(ends, start), bisect_right(ends, start + len(phrase) - 1)
    return [box for box, _ in lines[first : last + 1]]


def _rounded(bbox: Sequence[float]) -> tuple[float, ...]:
    return tuple(round(edge, 1) for edge in bbox)


def read_slabs(texts: Sequence[str]) -> tuple[Slab, ...] | None:
    """The rows of the table, or ``None`` if they do not add up.

    The fixed amount of each row must equal the tax at the top of the row before it. A misread
    figure or a missing row breaks that chain.
    """
    slabs: list[Slab] = []
    top: Decimal | None = None
    for source, text in enumerate(texts):
        for row in _ROW.finditer(text):
            if row["first"]:
                if slabs:
                    return None  # another table
                slabs.append(Slab(Decimal(0), Decimal(0), Decimal(0), source))
                top = _rupees(row["first"])
                continue
            over, fixed = _rupees(row["over"]), _rupees(row["fixed"] or "0")
            if not slabs or row["rate"] is None or over != top or _rupees(row["above"]) != over:
                return None
            last = slabs[-1]
            if fixed != last.fixed + (over - last.over) * last.percent / 100:
                return None
            slabs.append(Slab(over, fixed, Decimal(row["rate"]), source))
            top = _rupees(row["to"]) if row["to"] else None
            if top is None:
                return tuple(slabs)
    return None  # the last row, without an upper limit, was never reached


def _rupees(text: str) -> Decimal:
    return Decimal(text.replace(",", ""))
