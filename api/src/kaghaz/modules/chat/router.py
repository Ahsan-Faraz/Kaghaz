"""HTTP routes for chat. Thin: validate, call service, return schema."""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from kaghaz.core.principal import Principal
from kaghaz.http.deps import (
    ModelsDep,
    RateLimiterDep,
    ResourcesDep,
    SettingsDep,
    TenantSession,
    require,
)
from kaghaz.modules.chat import service
from kaghaz.modules.chat.recent import RecentAnswers
from kaghaz.modules.chat.schemas import AnswerRead, QuestionCreate
from kaghaz.security.permissions import Permission

router = APIRouter(prefix="/chat", tags=["chat"])
Asker = Annotated[Principal, Depends(require(Permission.CHAT_ASK))]


@router.post(
    "/answers",
    response_model=AnswerRead,
    status_code=status.HTTP_200_OK,
    summary="Ask a question about tax law",
    responses={429: {"description": "Too many questions"}, 503: {"description": "Model is down"}},
)
async def ask(
    *,
    body: QuestionCreate,
    principal: Asker,
    limiter: RateLimiterDep,
    models: ModelsDep,
    session: TenantSession,
    resources: ResourcesDep,
    settings: SettingsDep,
) -> AnswerRead:
    """Answers from the law in force for the year asked about, or refuses.

    Kept for a day so it can be reported as wrong; stored for good only if it is.
    """
    await service.check_rate(limiter, principal)
    return await service.reply(
        session,
        body,
        principal,
        desk=service.Desk(
            models, resources.answering, RecentAnswers(resources.redis), resources.trace_sink
        ),
        settings=settings,
    )
