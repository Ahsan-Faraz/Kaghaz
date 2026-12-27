"""Business logic for notices: ask for a reading, show it to its owner, draft a reply."""

import json
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.config import Settings
from kaghaz.core.deadlines import days_left
from kaghaz.core.enums import AuditAction, DocumentKind, DocumentStatus, NoticeStatus
from kaghaz.core.errors import ConflictError, NotFoundError
from kaghaz.core.pagination import Page
from kaghaz.core.principal import Principal
from kaghaz.db.base import utcnow
from kaghaz.db.models import Notice
from kaghaz.jobs.queue import JobQueue
from kaghaz.modules.audit.service import record
from kaghaz.modules.notices import repository
from kaghaz.modules.notices.draft import draft_reply
from kaghaz.modules.notices.schemas import (
    DraftReply,
    NoticeContent,
    NoticeCreate,
    NoticeRead,
    NoticeSummary,
)
from kaghaz.privacy.crypto import PiiCipher
from kaghaz.privacy.pii import unmask
from kaghaz.security.ratelimit import NOTICES_PER_USER, RateLimiter

log = structlog.get_logger(__name__)
_PAKISTAN = ZoneInfo("Asia/Karachi")
_STUCK = timedelta(minutes=45)  # longer than a worker task may run: its worker died


async def request_reading(
    session: AsyncSession,
    principal: Principal,
    data: NoticeCreate,
    *,
    queue: JobQueue,
    limiter: RateLimiter,
) -> NoticeSummary:
    """Queue an uploaded document to be read (again), in the language asked for.

    Raises:
        NotFoundError: There is no such upload in this tenant.
        ConflictError: Its pages are not ready yet, or it is being read right now.
    """
    await limiter.hit("notice", str(principal.user_id), NOTICES_PER_USER)
    document = await repository.get_document(session, data.document_id)
    if document is None or document.kind != DocumentKind.NOTICE:  # a case file is not a notice
        raise NotFoundError
    if document.status == DocumentStatus.QUARANTINED.value:
        raise ConflictError("This document is held until an admin has reviewed it.")
    if document.status != DocumentStatus.READY.value:
        raise ConflictError("The pages of this document have not been read yet.")
    notice = await repository.get_or_create(
        session, tenant_id=principal.tenant_id, document_id=document.id
    )
    if notice.status == NoticeStatus.PROCESSING.value and utcnow() - notice.updated_at < _STUCK:
        raise ConflictError("This notice is being read right now.")
    notice.status, notice.language = NoticeStatus.QUEUED.value, data.language
    _audit(session, principal, AuditAction.NOTICE_READ_REQUESTED, notice.id)
    await session.commit()
    try:
        await queue.enqueue_notice(document.id, principal.tenant_id)
    except Exception:  # reason: broker outage; the row stays queued and can be requested again
        log.exception("enqueue_failed", document_id=str(document.id))
    return NoticeSummary.model_validate(notice)


async def list_notices(
    session: AsyncSession, *, limit: int, cursor: UUID | None
) -> Page[NoticeSummary]:
    """The tenant's notices, newest first."""
    rows = await repository.list_page(session, limit=limit + 1, before=cursor)
    items = [NoticeSummary.model_validate(r) for r in rows[:limit]]
    return Page[NoticeSummary](items=items, next_cursor=items[-1].id if len(rows) > limit else None)


async def get_notice(session: AsyncSession, settings: Settings, notice_id: UUID) -> NoticeRead:
    """One notice with the original personal details, for its owner."""
    notice = await _get(session, notice_id)
    content = await _content(session, settings, notice)
    today = datetime.now(_PAKISTAN).date()
    return NoticeRead(
        **NoticeSummary.model_validate(notice).model_dump(),
        content=content,
        days_left=days_left(content.fields.deadline, today=today) if content else None,
    )


async def create_draft(
    session: AsyncSession, principal: Principal, settings: Settings, notice_id: UUID
) -> DraftReply:
    """A reply to complete by hand. It is returned, not stored and never sent.

    Raises:
        NotFoundError: There is no such notice in this tenant.
        ConflictError: The notice has not been read successfully.
    """
    notice = await _get(session, notice_id)
    content = await _content(session, settings, notice)
    if content is None:
        raise ConflictError("This notice has not been read yet.")
    _audit(session, principal, AuditAction.NOTICE_REPLY_DRAFTED, notice.id)
    await session.commit()
    return DraftReply(text=draft_reply(content.fields))


async def read_draft(
    session: AsyncSession, settings: Settings, notice_id: UUID
) -> DraftReply | None:
    """A draft made earlier, written again from the stored fields. Not a new draft: no audit."""
    content = await _content(session, settings, await _get(session, notice_id))
    return DraftReply(text=draft_reply(content.fields)) if content else None


async def get_masked(session: AsyncSession, notice_id: UUID) -> NoticeContent:
    """The stored reading with placeholders: the only version a model may see.

    Raises:
        NotFoundError: There is no such notice in this tenant.
        ConflictError: The notice has not been read successfully.
    """
    notice = await _get(session, notice_id)
    if notice.status != NoticeStatus.READY.value or notice.extracted is None:
        raise ConflictError("This notice has not been read yet.")
    return NoticeContent.model_validate_json(json.dumps(notice.extracted))


async def personal_details(
    session: AsyncSession, settings: Settings, notice_id: UUID
) -> dict[str, str]:
    """What each placeholder of a notice stands for. For the owner's screen only."""
    return await _values(session, settings, await _get(session, notice_id))


async def _get(session: AsyncSession, notice_id: UUID) -> Notice:
    notice = await repository.get(session, notice_id)
    if notice is None:  # absent or another tenant's: indistinguishable on purpose
        raise NotFoundError
    return notice


async def _content(
    session: AsyncSession, settings: Settings, notice: Notice
) -> NoticeContent | None:
    """The stored result with every placeholder replaced; ``None`` until it is ready."""
    if notice.status != NoticeStatus.READY.value or notice.extracted is None:
        return None
    values = await _values(session, settings, notice)
    return NoticeContent.model_validate_json(json.dumps(unmasked(notice.extracted, values)))


async def _values(session: AsyncSession, settings: Settings, notice: Notice) -> dict[str, str]:
    cipher = PiiCipher(settings.pii_encryption_keys.get_secret_value())
    encrypted = await repository.get_pii(session, notice.document_id)
    return {p: cipher.decrypt(v) for p, v in encrypted.items()}


def unmasked(value: Any, values: dict[str, str]) -> Any:  # noqa: ANN401  # reason: any JSON value
    """The value with every placeholder in it replaced."""
    if isinstance(value, str):
        return unmask(value, values)
    if isinstance(value, list):
        return [unmasked(item, values) for item in value]
    if isinstance(value, dict):
        return {key: unmasked(item, values) for key, item in value.items()}
    return value


def _audit(
    session: AsyncSession, principal: Principal, action: AuditAction, notice_id: UUID
) -> None:
    record(
        session,
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        action=action,
        target=f"notice:{notice_id}",
    )
