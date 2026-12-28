"""Database queries for agent runs. RLS limits every row to the tenant."""

from datetime import timedelta
from uuid import UUID

from sqlalchemy import and_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from kaghaz.core.enums import AgentStatus
from kaghaz.db.base import utcnow
from kaghaz.db.models import AgentRun, ToolCall


async def get(session: AsyncSession, run_id: UUID, *, user_id: UUID) -> AgentRun | None:
    """A run of this user, fresh from the database."""
    stmt = (
        select(AgentRun)
        .where(AgentRun.id == run_id, AgentRun.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    return (await session.scalars(stmt)).first()


async def list_page(
    session: AsyncSession, *, user_id: UUID, limit: int, before: UUID | None
) -> list[AgentRun]:
    """This user's runs, newest first (UUIDv7 ids are time-ordered)."""
    stmt = (
        select(AgentRun)
        .where(AgentRun.user_id == user_id)
        .options(defer(AgentRun.result))
        .order_by(AgentRun.id.desc())
        .limit(limit)
    )
    if before is not None:
        stmt = stmt.where(AgentRun.id < before)
    return list((await session.scalars(stmt)).all())


async def claim_waiting(session: AsyncSession, run_id: UUID, *, user_id: UUID, tool: str) -> bool:
    """Take a run that waits for this tool. Only one of two simultaneous requests succeeds."""
    return await _claim(
        session,
        run_id,
        user_id,
        and_(AgentRun.status == AgentStatus.WAITING.value, AgentRun.waiting_for == tool),
    )


async def claim_interrupted(
    session: AsyncSession, run_id: UUID, *, user_id: UUID, stuck: timedelta
) -> bool:
    """Take a run that stopped halfway, or whose server died while it was running."""
    died = and_(
        AgentRun.status == AgentStatus.RUNNING.value, AgentRun.updated_at < utcnow() - stuck
    )
    return await _claim(
        session, run_id, user_id, or_(AgentRun.status == AgentStatus.INTERRUPTED.value, died)
    )


async def _claim(session: AsyncSession, run_id: UUID, user_id: UUID, condition: object) -> bool:
    stmt = (
        update(AgentRun)
        .where(AgentRun.id == run_id, AgentRun.user_id == user_id, condition)  # type: ignore[arg-type]
        .values(status=AgentStatus.RUNNING.value, waiting_for=None, updated_at=utcnow())
        .returning(AgentRun.id)
        .execution_options(synchronize_session=False)
    )
    return (await session.scalars(stmt)).first() is not None


async def tool_calls(session: AsyncSession, run_id: UUID) -> list[ToolCall]:
    """The settled tool calls of a run, in order."""
    stmt = select(ToolCall).where(ToolCall.run_id == run_id).order_by(ToolCall.id)
    return list((await session.scalars(stmt)).all())
