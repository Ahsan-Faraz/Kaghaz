"""Business logic of the lookup endpoints. Everything here reads; nothing calls the writer model."""

import asyncio
from collections.abc import Sequence
from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.agent.tools import LAW_TITLES, LawName
from kaghaz.core.config import Settings
from kaghaz.core.deadlines import days_left
from kaghaz.core.enums import AuditAction
from kaghaz.core.errors import ForbiddenError, UpstreamUnavailableError
from kaghaz.core.pagination import Page
from kaghaz.core.types import TaxYear
from kaghaz.modules.audit.service import record
from kaghaz.modules.lookup.schemas import (
    LawRead,
    LawSearch,
    NoticeExplained,
    NoticeItem,
    PassageRead,
    WarningRead,
)
from kaghaz.modules.notices import service as notices
from kaghaz.rag.pipeline import AnswerOptions, Models, find_sources
from kaghaz.rag.rulings import Ruling, rulings_about
from kaghaz.rag.schemas import RetrievedChunk, SearchText
from kaghaz.rag.sections import get_section_parts
from kaghaz.rag.timefilter import TaxYearChoice, amendment_notes, choose_tax_year
from kaghaz.security.api_keys import KeyHolder

_PAKISTAN = ZoneInfo("Asia/Karachi")  # tax years start at midnight local time
_PASSAGES = 5  # per search: the reader pays for every word
_SECTION_PARTS = 8
_LONGEST_WAIT = 90.0  # seconds; an answer in progress holds the models


async def search_law(
    session: AsyncSession,
    asked: LawSearch,
    models: Models,
    *,
    turn: asyncio.Semaphore,
    settings: Settings,
) -> LawRead:
    """The best passages of published law, in the edition of the tax year.

    Raises:
        UpstreamUnavailableError: The models stayed busy with other questions for too long.
    """
    choice = _year(asked.tax_year, asked.query)
    options = AnswerOptions(settings.rerank_candidates, _PASSAGES, settings.answer_min_score)
    try:
        async with asyncio.timeout(_LONGEST_WAIT):
            await turn.acquire()
    except TimeoutError as error:
        raise UpstreamUnavailableError("Kaghaz is busy with another question.") from error
    try:
        found, _ = await find_sources(
            session, SearchText(asked.query), models, year=choice, options=options
        )
    finally:
        turn.release()
    return await _law(session, choice, found, said=[asked.query])


async def get_section(
    session: AsyncSession, law: LawName, section: str, *, tax_year: int | None
) -> LawRead:
    """A section in reading order, or the part that holds the subsection named."""
    choice = _year(tax_year, "")
    parts = await get_section_parts(
        session, LAW_TITLES[law], section, year=choice.year, limit=_SECTION_PARTS + 1
    )
    said = [f"section {section}"] if law == "income_tax" else []
    more = len(parts) > _SECTION_PARTS
    return await _law(session, choice, parts[:_SECTION_PARTS], said=said, more=more)


async def list_notices(
    session: AsyncSession, holder: KeyHolder, *, limit: int, cursor: UUID | None
) -> Page[NoticeItem]:
    """The tenant's notices, newest first."""
    _ensure_notices(holder)
    page = await notices.list_notices(session, limit=limit, cursor=cursor)
    items = [NoticeItem.model_validate(notice) for notice in page.items]
    return Page[NoticeItem](items=items, next_cursor=page.next_cursor)


async def explain_notice(
    session: AsyncSession, holder: KeyHolder, notice_id: UUID
) -> NoticeExplained:
    """The stored, masked reading. The audit log shows that it left Kaghaz.

    Raises:
        ForbiddenError: The key may not read notices.
        NotFoundError: There is no such notice in this tenant.
        ConflictError: The notice has not been read successfully.
    """
    _ensure_notices(holder)
    content = await notices.get_masked(session, notice_id)
    record(
        session,
        tenant_id=holder.tenant_id,
        user_id=None,
        action=AuditAction.NOTICE_READ_BY_KEY,
        target=f"notice:{notice_id} api_key:{holder.key_id}",
    )
    await session.commit()
    fields, today = content.fields, _today()
    named = [f"section {s}" for s in fields.section_invoked] if fields.law == "income_tax" else []
    return NoticeExplained(
        id=notice_id,
        fields=fields,
        explanation=[claim.text for claim in content.explanation],
        days_left=days_left(fields.deadline, today=today),
        today=today,
        law_tax_year=content.law_tax_year,
        truncated=content.truncated,
        court_rulings=_warnings(rulings_about(named, [])),
    )


def _ensure_notices(holder: KeyHolder) -> None:
    if not holder.reads_notices:
        raise ForbiddenError("This key may not read notices.")


def _today() -> date:
    return datetime.now(_PAKISTAN).date()


def _year(named: int | None, query: str) -> TaxYearChoice:
    if named is None:
        return choose_tax_year(query, today=_today())
    return TaxYearChoice(TaxYear(named), assumed=False, mentioned=(TaxYear(named),))


async def _law(
    session: AsyncSession,
    choice: TaxYearChoice,
    found: Sequence[RetrievedChunk],
    *,
    said: Sequence[str],
    more: bool = False,
) -> LawRead:
    notes = await amendment_notes(session, found)
    return LawRead(
        tax_year=choice.year.value,
        tax_year_assumed=choice.assumed,
        passages=[
            PassageRead(
                document_title=chunk.document_title,
                text=chunk.text,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                later_amendments=[
                    f"{n.act_title} (from tax year {n.from_tax_year})"
                    for n in notes
                    if n.chunk_id == chunk.chunk_id
                ],
            )
            for chunk in found
        ],
        more=more,
        court_rulings=_warnings(rulings_about(said, found)),
    )


def _warnings(rulings: Sequence[Ruling]) -> list[WarningRead]:
    return [WarningRead(text=r.text["en"], source_url=r.source_url, page=r.page) for r in rulings]
