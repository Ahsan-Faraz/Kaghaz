"""Masked answers kept for a day, so a user can report one as wrong.

Nothing else about a question is stored. A copy becomes permanent only when it is reported.
"""

from uuid import UUID

from pydantic import BaseModel, ConfigDict
from redis.asyncio import Redis

from kaghaz.core.principal import Principal
from kaghaz.rag.language import Language
from kaghaz.rag.schemas import RefusalReason

KEEP_SECONDS = 24 * 60 * 60


class SeenPassage(BaseModel):
    """A passage the model was given, copied because chunk ids change when law is re-indexed.

    A result that code worked out for a task has no document and no page.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    chunk_id: UUID
    document_id: UUID | None
    document_title: str
    page: int | None
    text: str
    cited: bool


class RecentAnswer(BaseModel):
    """An answer as reported: masked texts and the passages behind them."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    question: str
    answer: str  # empty when refused
    language: Language
    tax_year: int
    refusal: RefusalReason | None
    passages: list[SeenPassage]


class RecentAnswers:
    """Short-lived copies in Redis. Only the person who asked can read theirs back."""

    def __init__(self, redis: Redis) -> None:
        """Wrap the shared Redis client."""
        self._redis = redis

    async def keep(self, principal: Principal, answer_id: UUID, answer: RecentAnswer) -> None:
        """Keep an answer for a day."""
        await self._redis.set(_key(principal, answer_id), answer.model_dump_json(), ex=KEEP_SECONDS)

    async def find(self, principal: Principal, answer_id: UUID) -> RecentAnswer | None:
        """The answer, or ``None`` if it is too old or someone else's."""
        saved = await self._redis.get(_key(principal, answer_id))
        return RecentAnswer.model_validate_json(saved) if saved else None


def _key(principal: Principal, answer_id: UUID) -> str:
    return f"answer:{principal.tenant_id}:{principal.user_id}:{answer_id}"
