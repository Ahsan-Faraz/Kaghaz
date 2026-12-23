"""Business logic and authorisation for chat."""

from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.config import Settings
from kaghaz.core.principal import Principal
from kaghaz.modules.chat.schemas import (
    AmendmentRead,
    AnswerRead,
    ClaimRead,
    LineBoxRead,
    SourceRead,
)
from kaghaz.rag.pipeline import AnswerOptions, Models, answer_question
from kaghaz.rag.schemas import GroundedAnswer
from kaghaz.rag.timefilter import AmendmentNote, amendment_notes
from kaghaz.security.ratelimit import CHAT_PER_USER, RateLimiter

_PAKISTAN = ZoneInfo("Asia/Karachi")  # tax years start at midnight local time


async def check_rate(limiter: RateLimiter, principal: Principal) -> None:
    """Count the question against the user's limit."""
    await limiter.hit("chat", str(principal.user_id), CHAT_PER_USER)


async def ask(
    session: AsyncSession, question: str, models: Models, *, settings: Settings
) -> AnswerRead:
    """Answer a question for the tenant the session is bound to."""
    answer = await answer_question(
        session,
        question,
        models,
        today=datetime.now(_PAKISTAN).date(),
        options=AnswerOptions.from_settings(settings),
    )
    cited = sorted({n for claim in answer.claims for n in claim.citations})
    notes = await amendment_notes(session, [answer.sources[n - 1] for n in cited]) if cited else []
    return _to_read(answer, cited, notes)


def _to_read(answer: GroundedAnswer, cited: list[int], notes: list[AmendmentNote]) -> AnswerRead:
    """Only cited passages are returned; removed claims never leave the server."""
    return AnswerRead(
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
        refusal=answer.refusal,
        clarifying_question=answer.clarifying_question,
    )
