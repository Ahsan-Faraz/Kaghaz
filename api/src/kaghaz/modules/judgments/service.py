"""Business logic for judgments: search them, add a firm's own, correct what was read."""

import re
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.config import Settings
from kaghaz.core.enums import AuditAction, CaseTopic, Court, DocumentKind
from kaghaz.core.errors import (
    ForbiddenError,
    NotFoundError,
    UpstreamUnavailableError,
    ValidationFailedError,
)
from kaghaz.core.pagination import Page
from kaghaz.core.principal import Principal
from kaghaz.ingest.intake import AsyncReader
from kaghaz.jobs.queue import JobQueue
from kaghaz.ml.embedder import Embedder
from kaghaz.modules.audit.service import record
from kaghaz.modules.documents import service as documents
from kaghaz.modules.judgments.schemas import (
    CaseFactsUpdate,
    CasePassageRead,
    CaseRead,
    CaseScope,
    CaseSearch,
    CaseSection,
)
from kaghaz.privacy.pii import mask_identifiers
from kaghaz.rag.judgments import CaseFilter, CaseHit, get_case, list_cases, search_cases
from kaghaz.security.ratelimit import CASE_SEARCHES_PER_USER, CASE_UPLOADS_PER_USER, RateLimiter
from kaghaz.storage.files import FileStore

# "u/s 122(9)", "7E", "236-K", "214(C)": the letter in capitals belongs to the number.
_SECTION = re.compile(r"(\d{1,3})\s?-?\s?(?:\(([A-Z])\)|([A-Za-z]{0,3})\b)")


async def browse(
    session: AsyncSession, chosen: CaseFilter, *, limit: int, cursor: UUID | None
) -> Page[CaseRead]:
    """Judgments that pass the filter, newest first."""
    hits = await list_cases(session, chosen, limit=limit + 1, after=cursor)
    items = [_read(hit) for hit in hits[:limit]]
    more = len(hits) > limit
    return Page[CaseRead](items=items, next_cursor=items[-1].document_id if more else None)


async def search(
    session: AsyncSession,
    principal: Principal,
    asked: CaseSearch,
    *,
    embedder: Embedder | None,
    limiter: RateLimiter,
) -> list[CaseRead]:
    """Judgments for a question, best first, with the passages that match.

    Raises:
        UpstreamUnavailableError: This server runs without a search model.
    """
    await limiter.hit("case-search", str(principal.user_id), CASE_SEARCHES_PER_USER)
    if embedder is None:
        raise UpstreamUnavailableError
    chosen = case_filter(asked.court, asked.topic, asked.section, asked.scope)
    question = mask_identifiers(asked.question)
    hits = await search_cases(session, question, embedder, chosen, limit=asked.limit)
    return [_read(hit) for hit in hits]


def case_filter(
    court: Court | None, topic: CaseTopic | None, section: str | None, scope: CaseScope
) -> CaseFilter:
    """The filter for what a person chose."""
    return CaseFilter(
        court=court,
        topic=topic,
        section=base_section(section),
        own_only=scope == "own",
        published_only=scope == "published",
    )


def base_section(text: str | None) -> str | None:
    """The section number without its subsection: ``u/s 122(9)`` gives ``122``.

    Raises:
        ValidationFailedError: There is no section number in the text.
    """
    if not text or not text.strip():
        return None
    match = _SECTION.search(text)
    if match is None:
        raise ValidationFailedError("Write a section number such as 122 or 7E.")
    return match[1] + (match[2] or match[3] or "").upper()


async def get(session: AsyncSession, document_id: UUID) -> CaseRead:
    """One visible judgment.

    Raises:
        NotFoundError: It does not exist, is another tenant's, or has not been read yet.
    """
    hit = await get_case(session, document_id)
    if hit is None:
        raise NotFoundError
    return _read(hit)


async def upload(
    session: AsyncSession,
    principal: Principal,
    *,
    settings: Settings,
    store: FileStore,
    queue: JobQueue,
    limiter: RateLimiter,
    reader: AsyncReader,
    title: str | None,
    filename: str | None,
) -> documents.UploadResult:
    """Store a firm's own case file. It is scanned, masked and indexed for that firm only."""
    await limiter.hit("case-upload", str(principal.user_id), CASE_UPLOADS_PER_USER)
    return await documents.upload(
        session,
        principal,
        settings=settings,
        store=store,
        queue=queue,
        reader=reader,
        title=title,
        filename=filename,
        kind=DocumentKind.JUDGMENT,
    )


async def correct_facts(
    session: AsyncSession, principal: Principal, document_id: UUID, facts: CaseFactsUpdate
) -> CaseRead:
    """Replace the facts of a firm's own case file.

    Raises:
        NotFoundError: There is no such judgment for this tenant.
        ForbiddenError: It is a published judgment.
    """
    hit = await get_case(session, document_id)
    if hit is None:
        raise NotFoundError
    judgment = hit.judgment
    if judgment.tenant_id is None:  # row-level security would refuse the update as well
        raise ForbiddenError
    judgment.court = facts.court.value if facts.court else None
    judgment.case_no, judgment.decided_on = facts.case_no or None, facts.decided_on
    judgment.topics, judgment.checked = [topic.value for topic in facts.topics], True
    record(
        session,
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        action=AuditAction.CASE_FACTS_CORRECTED,
        target=f"document:{document_id}",
    )
    result = _read(hit)
    await session.commit()
    return result


def _read(hit: CaseHit) -> CaseRead:
    judgment, document = hit.judgment, hit.document
    return CaseRead.model_validate(
        {
            "document_id": document.id,
            "title": document.title,
            "court": judgment.court,
            "case_no": judgment.case_no,
            "decided_on": judgment.decided_on,
            "topics": judgment.topics,
            "sections": [CaseSection.model_validate(s) for s in judgment.sections],
            "note": judgment.note,
            "source_url": document.source_url,
            "page_count": document.page_count,
            "first_page": min(judgment.pages or [1]),
            "is_published": judgment.tenant_id is None,
            "facts_checked": judgment.checked,
            "passages": [CasePassageRead.model_validate(p) for p in hit.passages],
        }
    )
