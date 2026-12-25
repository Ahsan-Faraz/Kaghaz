"""Read one uploaded notice from start to finish. Runs in the worker."""

import asyncio
import re
from collections.abc import Sequence
from datetime import date
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import DocumentStatus, NoticeStatus, ScanStatus
from kaghaz.core.errors import UpstreamUnavailableError
from kaghaz.core.types import FIRST_TAX_YEAR, TaxYear
from kaghaz.db.models import Document, Notice, PageLine
from kaghaz.ingest.hold import HELD, get_scan, hold
from kaghaz.ingest.screen import screen
from kaghaz.llm.adapter import LLM
from kaghaz.modules.notices import repository
from kaghaz.modules.notices.extraction import (
    MAX_CHARS,
    as_source,
    assess_risk,
    explain,
    extract_fields,
)
from kaghaz.modules.notices.schemas import (
    ExplanationClaim,
    Law,
    NoticeContent,
    NoticeFields,
    NoticeLineBox,
    NoticeSource,
)
from kaghaz.privacy.crypto import PiiCipher
from kaghaz.privacy.names import NameModel
from kaghaz.privacy.pii import mask_document
from kaghaz.rag.language import Language
from kaghaz.rag.schemas import CheckedClaim, RetrievedChunk
from kaghaz.rag.sections import get_sections

log = structlog.get_logger(__name__)
_LAW_TITLES: dict[Law, str] = {
    "income_tax": "Income Tax Ordinance",
    "sales_tax": "Sales Tax Act",
    "federal_excise": "Federal Excise Act",
    "customs": "Customs Act",
}
_MAX_SECTIONS = 3
_MIN_CHARS = 40  # less than this is a blank or unreadable scan
_ARABIC = re.compile(r"[\u0600-\u06ff]")


async def read_notice(
    session: AsyncSession,
    llm: LLM,
    cipher: PiiCipher,
    document_id: UUID,
    *,
    names: NameModel,
    today: date,
) -> NoticeStatus:
    """Mask a notice, fill in its fields, explain it with the law it names, and save the result.

    The original text never leaves this function: the model gets the masked copy, and the map
    back to the original values is stored encrypted. No transaction stays open while the model
    works. Safe to run again: the result replaces the earlier one.

    Args:
        session: Session of the tenant that owns the document.
        llm: The language model.
        cipher: Encrypts the personal details.
        document_id: A document whose pages are already read.
        names: Finds names in running text, so they are masked too.
        today: Current date, used when the notice has none.

    Returns:
        ``READY`` or ``FAILED``; the reason of a failure is in ``error_code``. A document that
        was not scanned, or was held, is never given to the model.
    """
    document = await repository.get_document(session, document_id)
    if (
        document is None
        or document.tenant_id is None
        or document.status != DocumentStatus.READY.value
    ):
        log.warning("notice_document_not_ready", document_id=str(document_id))
        return NoticeStatus.FAILED
    scan = await get_scan(session, document_id)
    if scan is None or scan.status not in {ScanStatus.CLEAN, ScanStatus.RELEASED}:
        log.warning("notice_document_not_scanned", document_id=str(document_id))
        return NoticeStatus.FAILED
    trusted = scan.status == ScanStatus.RELEASED  # an admin has read it
    notice = await repository.get_or_create(
        session, tenant_id=document.tenant_id, document_id=document_id
    )
    notice.status, notice.error_code = NoticeStatus.PROCESSING.value, None
    text = printed_text(await repository.printed_lines(session, document_id))
    if len(text.strip()) < _MIN_CHARS:
        return await _fail(session, notice, "no_text")
    masked = await asyncio.to_thread(mask_document, text, names)
    await repository.replace_pii(
        session,
        tenant_id=document.tenant_id,
        document_id=document_id,
        encrypted={p: cipher.encrypt(v) for p, v in masked.values.items()},
    )
    language: Language = notice.language  # type: ignore[assignment]  # reason: database constraint
    await session.commit()
    try:
        if not trusted and await _held_by_model(session, llm, masked.text, document):
            return await _fail(session, notice, HELD)
        content = await _read(
            session, llm, masked.text, document_id, language=language, today=today
        )
    except UpstreamUnavailableError:
        return await _fail(session, notice, "model_unavailable")
    notice.extracted = content.model_dump(mode="json")
    notice.risk_level = assess_risk(content.fields).value
    notice.status = NoticeStatus.READY.value
    await session.commit()
    log.info("notice_ready", document_id=str(document_id), unconfirmed=content.fields.not_confirmed)
    return NoticeStatus.READY


async def _held_by_model(session: AsyncSession, llm: LLM, masked: str, document: Document) -> bool:
    """The second scan layer. It reads exactly the part the next model calls will read."""
    findings, _ = await screen(llm, masked[:MAX_CHARS])
    if findings:
        await hold(session, document, findings)
    return bool(findings)


async def _read(
    session: AsyncSession,
    llm: LLM,
    masked: str,
    document_id: UUID,
    *,
    language: Language,
    today: date,
) -> NoticeContent:
    fields, _ = await extract_fields(llm, masked)
    year = _edition(fields, today)
    law: list[RetrievedChunk] = []
    if title := _LAW_TITLES.get(fields.law):
        law = await get_sections(session, title, fields.section_invoked[:_MAX_SECTIONS], year=year)
        await session.commit()
    sources = [as_source(masked, document_id), *law]
    claims, _ = await explain(llm, sources, language=language, year=year)
    return NoticeContent(
        fields=fields,
        explanation=[
            ExplanationClaim(text=c.text, citations=list(c.citations), condition=c.condition)
            for c in claims
        ],
        sources=_cited(sources, claims),
        law_tax_year=year.value,
        truncated=len(masked) > MAX_CHARS,
    )


def _edition(fields: NoticeFields, today: date) -> TaxYear:
    """The law in force on the day of the notice.

    The sections a notice names give the office its powers (to ask, audit or recover), and those
    are the powers it had when it wrote, whatever tax year the notice is about.
    """
    issued = fields.issue_date
    return TaxYear.containing(issued if issued and issued.year >= FIRST_TAX_YEAR else today)


def _cited(sources: Sequence[RetrievedChunk], claims: Sequence[CheckedClaim]) -> list[NoticeSource]:
    numbers = sorted({n for claim in claims for n in claim.citations})
    return [
        NoticeSource(
            number=n,
            is_notice=n == 1,
            document_id=source.document_id,
            title=None if n == 1 else source.document_title,
            section=source.hierarchy.get("section"),
            page=source.page_start,
            line_boxes=[NoticeLineBox.model_validate(box) for box in source.line_boxes],
        )
        for n in numbers
        for source in [sources[n - 1]]
    ]


async def _fail(session: AsyncSession, notice: Notice, code: str) -> NoticeStatus:
    notice.status, notice.error_code = NoticeStatus.FAILED.value, code
    await session.commit()
    log.warning("notice_failed", document_id=str(notice.document_id), code=code)
    return NoticeStatus.FAILED


def printed_text(lines: Sequence[PageLine]) -> str:
    """The page as text, with everything printed at the same height on one line.

    Forms print a label and its value as separate pieces ("Name:" and the name). Side by side,
    masking and the model can tell that they belong together.
    """
    rows: list[list[PageLine]] = []
    for line in sorted(lines, key=lambda item: (item.page_no, _middle(item))):
        if rows and _same_row(rows[-1][-1], line):
            rows[-1].append(line)
        else:
            rows.append([line])
    return "\n".join(_join(row) for row in rows)


def _middle(line: PageLine) -> float:
    return (line.bbox[1] + line.bbox[3]) / 2


def _same_row(one: PageLine, other: PageLine) -> bool:
    height = min(one.bbox[3] - one.bbox[1], other.bbox[3] - other.bbox[1])
    return one.page_no == other.page_no and abs(_middle(one) - _middle(other)) < height / 2


def _join(row: Sequence[PageLine]) -> str:
    text = "".join(line.text for line in row)
    right_to_left = len(_ARABIC.findall(text)) > len(text) / 2
    ordered = sorted(row, key=lambda line: line.bbox[0], reverse=right_to_left)
    return "  ".join(line.text.strip() for line in ordered)
