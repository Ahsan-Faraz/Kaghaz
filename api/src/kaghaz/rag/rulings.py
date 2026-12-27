"""Court rulings that strike down a provision the law books still print.

The Ordinance keeps printing a section after a court has struck it down, so an answer can quote the
book correctly and still mislead. The list is short and written by hand from the ruling itself: a
model never decides that a law is void, and never writes the warning.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.db.models import Document
from kaghaz.rag.language import Language
from kaghaz.rag.schemas import GroundedAnswer, RetrievedChunk


@dataclass(frozen=True, slots=True)
class Ruling:
    """A ruling on one section of one law."""

    section: str
    law: re.Pattern[str]  # title of the documents that print the section
    asked: re.Pattern[str]  # wording that means this section
    decided_on: date
    source_url: str  # official copy; also how the judgment library knows it
    page: int  # where the court says so
    text: dict[Language, str]


@dataclass(frozen=True, slots=True)
class RulingNote:
    """A warning to show with an answer. No document: the judgment is not installed here."""

    text: str
    decided_on: date
    source_url: str
    page: int
    document_id: UUID | None


_SECTION_7E = re.compile(
    r"(?<!rule )(?<!paragraph )\b7(?:-?e|\(e\))(?![\w-])"
    r"|\b(?:section|sec\.?|dafa+)\s*7\s*-?\s*e(?![\w-])"
    r"|(?:7|۷)\s*-?\s*ای(?!\w|\s*میل)"  # noqa: RUF001
    r"|\bdeemed income\b.*\b(?:propert(?:y|ies)|assets?|plots?|land|houses?|zameen|ghar)\b"
    r"|\b(?:propert(?:y|ies)|assets?|plots?|land|houses?|zameen|ghar)\b.*\bdeemed income\b",
    re.IGNORECASE | re.DOTALL,
)

RULINGS = (
    Ruling(
        section="7E",
        law=re.compile(r"^Income Tax Ordinance"),
        asked=_SECTION_7E,
        decided_on=date(2026, 5, 7),
        source_url="https://download1.fbr.gov.pk/Docs/202677107228384Appealno2721of2026.pdf",
        page=5,
        text={
            "en": "On 7 May 2026 the Federal Constitutional Court struck down section 7E (tax on "
            "deemed income) of the Income Tax Ordinance. It held the section void from the start "
            "and set aside all notices and proceedings under it. Check with a tax advisor for "
            "anything newer.",
            "ur": "7 مئی 2026 کو وفاقی آئینی عدالت نے انکم ٹیکس آرڈیننس کی دفعہ 7E (فرضی آمدنی پر "  # noqa: RUF001, RUF100
            "ٹیکس) کو کالعدم قرار دے دیا۔ عدالت کے مطابق یہ دفعہ شروع سے ہی کالعدم تھی، اور اس کے "  # noqa: RUF001
            "تحت تمام نوٹس اور کارروائیاں ختم کر دی گئیں۔ اس کے بعد کی کسی تبدیلی کے لیے ٹیکس "  # noqa: RUF001
            "مشیر سے تصدیق کریں۔",  # noqa: RUF001
            "roman_ur": "7 May 2026 ko Federal Constitutional Court ne Income Tax Ordinance ka "
            "section 7E (deemed income par tax) khatam kar diya. Court ke mutabiq yeh section "
            "shuru se hi ghair qanooni tha, aur is ke tehat tamam notice aur karwaiyan bhi khatam "
            "kar di gayin. Is ke baad ki kisi tabdeeli ke liye tax advisor se tasdeeq karein.",
        },
    ),
)


def rulings_on(answer: GroundedAnswer, cited: Sequence[RetrievedChunk]) -> list[Ruling]:
    """Rulings on what was asked about, what the answer says, or what it cites.

    The tax year does not matter: a section that is void from the start was never good law. A
    refusal needs the warning too, because "not found" would hide the reason.
    """
    return rulings_about([answer.question, *(claim.text for claim in answer.claims)], cited)


def rulings_about(said: Sequence[str], cited: Sequence[RetrievedChunk]) -> list[Ruling]:
    """Rulings on a provision that is named in a text or printed in a passage."""
    return [
        ruling
        for ruling in RULINGS
        if any(ruling.asked.search(text) for text in said)
        or any(_prints(chunk, ruling) for chunk in cited)
    ]


async def ruling_notes(
    session: AsyncSession, answer: GroundedAnswer, cited: Sequence[RetrievedChunk]
) -> list[RulingNote]:
    """The warnings for an answer, each with the published judgment if it is in the library."""
    return await link_rulings(session, rulings_on(answer, cited), answer.language)


async def link_rulings(
    session: AsyncSession, rulings: Sequence[Ruling], language: Language
) -> list[RulingNote]:
    """Warnings in the reader's language, linked to the judgment if it is in the library."""
    if not rulings:
        return []
    stmt = select(Document.source_url, Document.id).where(
        Document.source_url.in_([r.source_url for r in rulings]),
        Document.tenant_id.is_(None),
        Document.kind == "judgment",
        Document.status == "ready",
    )
    stored = {row.source_url: row.id for row in await session.execute(stmt)}
    return [
        RulingNote(
            text=r.text[language],
            decided_on=r.decided_on,
            source_url=r.source_url,
            page=r.page,
            document_id=stored.get(r.source_url),
        )
        for r in rulings
    ]


def _prints(chunk: RetrievedChunk, ruling: Ruling) -> bool:
    """Whether the passage is the section itself. Schedules reuse the same numbers."""
    place = chunk.hierarchy
    return (
        place.get("section") == ruling.section
        and "schedule" not in place
        and ruling.law.match(chunk.document_title) is not None
    )
