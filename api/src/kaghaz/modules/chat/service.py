"""Business logic and authorisation for chat."""

import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.config import Settings
from kaghaz.core.principal import Principal
from kaghaz.modules.chat.recent import RecentAnswer, RecentAnswers, SeenPassage
from kaghaz.modules.chat.schemas import (
    AmendmentRead,
    AnswerRead,
    ClaimRead,
    LineBoxRead,
    QuestionCreate,
    RulingRead,
    SourceRead,
)
from kaghaz.privacy.pii import mask_identifiers
from kaghaz.rag.pipeline import AnswerOptions, Models, answer_question
from kaghaz.rag.rulings import RulingNote, ruling_notes
from kaghaz.rag.schemas import GroundedAnswer
from kaghaz.rag.timefilter import AmendmentNote, amendment_notes
from kaghaz.security.ratelimit import CHAT_PER_USER, RateLimiter

_PAKISTAN = ZoneInfo("Asia/Karachi")  # tax years start at midnight local time


async def check_rate(limiter: RateLimiter, principal: Principal) -> None:
    """Count the question against the user's limit."""
    await limiter.hit("chat", str(principal.user_id), CHAT_PER_USER)


async def answer(
    session: AsyncSession, asked: QuestionCreate, models: Models, *, settings: Settings
) -> GroundedAnswer:
    """Answer a question for the tenant the session is bound to."""
    return await answer_question(
        session,
        asked.question,
        models,
        today=datetime.now(_PAKISTAN).date(),
        options=AnswerOptions.from_settings(settings),
        facts=asked.facts,
    )


async def present(
    session: AsyncSession, answer: GroundedAnswer, recent: RecentAnswers, principal: Principal
) -> AnswerRead:
    """The answer as the user sees it. A masked copy is kept for a day, for reporting."""
    cited = sorted({n for claim in answer.claims for n in claim.citations})
    passages = [answer.sources[n - 1] for n in cited]
    notes = await amendment_notes(session, passages)
    rulings = await ruling_notes(session, answer, passages)
    answer_id = uuid.uuid7()
    await recent.keep(principal, answer_id, _snapshot(answer, cited))
    return _to_read(answer_id, answer, cited, notes=notes, rulings=rulings)


def _snapshot(answer: GroundedAnswer, cited: list[int]) -> RecentAnswer:
    """What a report needs. The passages are published law, so only the texts are masked."""
    return RecentAnswer(
        question=answer.question,
        answer=mask_identifiers("\n".join(c.text for c in answer.claims)),
        language=answer.language,
        tax_year=answer.tax_year.value,
        refusal=answer.refusal,
        passages=[
            SeenPassage(
                chunk_id=s.chunk_id,
                document_id=s.document_id,
                document_title=s.document_title,
                page=s.page_start,
                text=s.text,
                cited=n in cited,
            )
            for n, s in enumerate(answer.sources, start=1)
        ],
    )


def _to_read(
    answer_id: uuid.UUID,
    answer: GroundedAnswer,
    cited: list[int],
    *,
    notes: list[AmendmentNote],
    rulings: list[RulingNote],
) -> AnswerRead:
    """Only cited passages are returned; removed claims never leave the server."""
    return AnswerRead(
        answer_id=answer_id,
        language=answer.language,
        tax_year=answer.tax_year.value,
        tax_year_assumed=answer.tax_year_assumed,
        claims=[
            ClaimRead.model_validate(
                {
                    "text": c.text,
                    "citations": list(c.citations),
                    "support": c.verdict.value,
                    "condition": c.condition,
                }
            )
            for c in answer.claims
        ],
        sources=[
            SourceRead(
                number=n,
                chunk_id=s.chunk_id,
                document_id=s.document_id,
                document_title=s.document_title,
                source_version=s.source_version,
                hierarchy=s.hierarchy,
                text=s.text,
                page_start=s.page_start,
                page_end=s.page_end,
                line_boxes=[LineBoxRead.model_validate(b) for b in s.line_boxes],
            )
            for n in cited
            for s in [answer.sources[n - 1]]
        ],
        later_amendments=[
            AmendmentRead(act_title=n.act_title, from_tax_year=n.from_tax_year.value) for n in notes
        ],
        court_rulings=[RulingRead.model_validate(r) for r in rulings],
        refusal=answer.refusal,
        clarifying_question=answer.clarifying_question,
        needs=answer.needs,
    )
