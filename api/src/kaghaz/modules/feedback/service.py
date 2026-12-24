"""Report a wrong answer, find out what failed, and turn it into a regression test."""

import re
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import AuditAction, ReportStatus
from kaghaz.core.errors import ConflictError, NotFoundError, ValidationFailedError
from kaghaz.core.pagination import Page
from kaghaz.core.principal import Principal
from kaghaz.core.types import TaxYear
from kaghaz.db.base import utcnow
from kaghaz.db.models import AnswerFeedback
from kaghaz.modules.audit.service import record
from kaghaz.modules.chat.recent import RecentAnswers
from kaghaz.modules.feedback import repository
from kaghaz.modules.feedback.cause import Evidence, find_quote, suggest_cause, was_shown
from kaghaz.modules.feedback.schemas import (
    CauseRead,
    ConfirmCreate,
    Correction,
    ReportCreate,
    ReportCreated,
    ReportDetail,
    ReportRead,
    TestCaseRead,
)
from kaghaz.privacy.pii import mask_identifiers
from kaghaz.security.ratelimit import REPORTS_PER_USER, RateLimiter

_PLACE = ("section", "schedule", "part", "division")


@dataclass(frozen=True, slots=True)
class _Place:
    """Where the law says the words: as shown to the reviewer, and as the test checks it."""

    title: str
    passage: dict[str, str]


async def report(
    session: AsyncSession,
    principal: Principal,
    data: ReportCreate,
    *,
    recent: RecentAnswers,
    limiter: RateLimiter,
) -> ReportCreated:
    """Save an answer the caller got within the last day as wrong.

    Raises:
        NotFoundError: The answer is too old, or someone else's.
        ConflictError: It was already reported.
    """
    await limiter.hit("report", str(principal.user_id), REPORTS_PER_USER)
    answer = await recent.find(principal, data.answer_id)
    if answer is None:
        raise NotFoundError("This answer is more than a day old. Ask again, then report it.")
    row = AnswerFeedback(
        tenant_id=principal.tenant_id,
        answer_id=data.answer_id,
        reported_by=principal.user_id,
        question_masked=answer.question,
        answer_masked=answer.answer,
        comment_masked=mask_identifiers(data.comment) if data.comment else None,
        language=answer.language,
        tax_year=answer.tax_year,
        refusal=answer.refusal.value if answer.refusal else None,
        passages=[p.model_dump(mode="json") for p in answer.passages],
    )
    repository.add(session, row)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError("You have already reported this answer.") from exc
    _audit(session, principal, AuditAction.ANSWER_REPORTED, row.id)
    await session.commit()
    return ReportCreated(id=row.id)


async def list_reports(
    session: AsyncSession, *, status: ReportStatus | None, limit: int, cursor: UUID | None
) -> Page[ReportRead]:
    """A page of the tenant's reports."""
    rows = await repository.list_page(session, status=status, limit=limit + 1, before=cursor)
    items = [ReportRead.model_validate(r) for r in rows[:limit]]
    return Page[ReportRead](items=items, next_cursor=items[-1].id if len(rows) > limit else None)


async def get_report(session: AsyncSession, report_id: UUID) -> ReportDetail:
    """One report with its passages."""
    return ReportDetail.model_validate(await _get(session, report_id))


async def find_cause(session: AsyncSession, report_id: UUID, data: Correction) -> CauseRead:
    """Which stage most likely failed, given the right answer. Changes nothing."""
    cause, _ = await _examine(session, await _get(session, report_id), data)
    return cause


async def confirm(
    session: AsyncSession, principal: Principal, report_id: UUID, data: ConfirmCreate
) -> ReportRead:
    """Accept a report as a real mistake and build its test case.

    Raises:
        ConflictError: The report was already reviewed.
        ValidationFailedError: The words are not in the stored law, so no test can check them.
    """
    row = await _get_new(session, report_id)
    suggested, places = await _examine(session, row, data)
    if not places and not data.should_refuse:
        raise ValidationFailedError(
            "These words aren't in the stored law for that tax year. Fix the stored law first, "
            "or copy the words exactly as printed."
        )
    row.status = ReportStatus.CONFIRMED.value
    row.suggested_cause = suggested.cause.value
    row.confirmed_cause = data.cause.value
    row.correct_answer = mask_identifiers(data.correct_answer) if data.correct_answer else None
    row.test_case = _test_case(row, data, places)
    _close(row, principal)
    _audit(session, principal, AuditAction.REPORT_CONFIRMED, row.id)
    await session.commit()
    return ReportRead.model_validate(row)


async def reject(session: AsyncSession, principal: Principal, report_id: UUID) -> ReportRead:
    """Close a report whose answer was right after all."""
    row = await _get_new(session, report_id)
    row.status = ReportStatus.REJECTED.value
    _close(row, principal)
    _audit(session, principal, AuditAction.REPORT_REJECTED, row.id)
    await session.commit()
    return ReportRead.model_validate(row)


async def promote(session: AsyncSession, principal: Principal, report_id: UUID) -> TestCaseRead:
    """Hand out the test case of a confirmed report. A person adds it to the repository."""
    row = await _get(session, report_id, for_update=True)
    if row.test_case is None:
        raise ConflictError("Confirm the mistake first.")
    if row.status == ReportStatus.CONFIRMED.value:
        row.status = ReportStatus.PROMOTED.value
        _audit(session, principal, AuditAction.REPORT_PROMOTED, row.id)
    case = TestCaseRead(case=row.test_case)
    await session.commit()
    return case


async def _get(
    session: AsyncSession, report_id: UUID, *, for_update: bool = False
) -> AnswerFeedback:
    row = await repository.get(session, report_id, for_update=for_update)
    if row is None:
        raise NotFoundError
    return row


async def _get_new(session: AsyncSession, report_id: UUID) -> AnswerFeedback:
    row = await _get(session, report_id, for_update=True)
    if row.status != ReportStatus.NEW.value:
        raise ConflictError("This report has already been reviewed.")
    return row


async def _examine(
    session: AsyncSession, row: AnswerFeedback, data: Correction
) -> tuple[CauseRead, list[_Place]]:
    """The likely cause, and where the proving words are in the stored law."""
    seen = [p["text"] for p in row.passages]
    places = await _locate(session, data, seen) if data.law_quote else []
    cause, reason = suggest_cause(
        Evidence(
            used_year=row.tax_year,
            right_year=data.tax_year,
            should_refuse=data.should_refuse,
            in_right_edition=bool(places),
            was_found=data.law_quote is not None and was_shown(seen, data.law_quote),
        )
    )
    return CauseRead(cause=cause, reason=reason, found_in=[p.title for p in places]), places


async def _locate(session: AsyncSession, data: Correction, seen: list[str]) -> list[_Place]:
    """Every place in the right edition that says the words.

    The law repeats itself (the same rate for residents and non-residents), so places the model
    was given win over places it was not: those are what the question is about.
    """
    quote = data.law_quote or ""
    given: dict[str, _Place] = {}
    others: dict[str, _Place] = {}
    for chunk, title in await repository.law_with_words(session, quote, TaxYear(data.tax_year)):
        if words := find_quote(chunk.text, quote):
            place = {k: chunk.hierarchy[k] for k in _PLACE if k in chunk.hierarchy}
            # Without "(amended up to ...)": the test must hold for later editions too.
            law = re.sub(r"\s*\(.*$", "", title)
            found = _Place(chunk.text.partition("\n")[0], {"law": law, **place, "contains": words})
            (given if chunk.text in seen else others).setdefault(str({"law": law, **place}), found)
    return list((given or others).values())


def _test_case(row: AnswerFeedback, data: ConfirmCreate, places: list[_Place]) -> dict[str, Any]:
    """The report in the shape of ``kaghaz_eval.schemas.GoldenCase``."""
    return {
        "id": f"report-{row.id.hex[-12:]}",
        "question": row.question_masked,
        "language": row.language,
        "tax_year": data.tax_year,
        "expected_answer": [row.correct_answer] if row.correct_answer else [],
        "expected_passages": [p.passage for p in places],
        "should_refuse": data.should_refuse,
        "tags": ["regression", data.cause.value],
        "reviewed": False,  # confirmed by a user, not by a tax professional
    }


def _close(row: AnswerFeedback, principal: Principal) -> None:
    row.reviewed_by = principal.user_id
    row.reviewed_at = utcnow()


def _audit(
    session: AsyncSession, principal: Principal, action: AuditAction, report_id: UUID
) -> None:
    record(
        session,
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        action=action,
        target=f"answer_feedback:{report_id}",
    )
