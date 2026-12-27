"""Saves the state of a run in our own tables.

LangGraph's Postgres saver opens its own connections and knows nothing about tenants. This one
goes through the normal session, so row-level security protects saved state like everything else.
Only what the agent needs is implemented: save, continue, delete.
"""

import uuid
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import AbstractAsyncContextManager
from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import (
    WRITES_IDX_MAP,
    BaseCheckpointSaver,
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
    get_checkpoint_id,
    get_serializable_checkpoint_metadata,
)
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.db.models import AgentCheckpoint, AgentCheckpointWrite

type OpenSession = Callable[[], AbstractAsyncContextManager[AsyncSession]]


class TenantSaver(BaseCheckpointSaver[str]):
    """Checkpoints of one tenant's runs. The thread id is the run id."""

    def __init__(self, open_session: OpenSession, tenant_id: uuid.UUID) -> None:
        """``open_session`` must give sessions bound to ``tenant_id``."""
        super().__init__()
        self._open = open_session
        self._tenant_id = tenant_id

    async def aget_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        """The newest saved state of a run, or the one the config names."""
        run_id = _run_id(config)
        stmt = select(AgentCheckpoint).where(AgentCheckpoint.run_id == run_id)
        if wanted := get_checkpoint_id(config):
            stmt = stmt.where(AgentCheckpoint.checkpoint_id == wanted)
        async with self._open() as session:
            # Checkpoint ids are time-ordered.
            row = (
                await session.scalars(stmt.order_by(AgentCheckpoint.checkpoint_id.desc()).limit(1))
            ).first()
            if row is None:
                return None
            written = await session.scalars(
                select(AgentCheckpointWrite)
                .where(
                    AgentCheckpointWrite.run_id == run_id,
                    AgentCheckpointWrite.checkpoint_id == row.checkpoint_id,
                )
                .order_by(
                    AgentCheckpointWrite.task_path,
                    AgentCheckpointWrite.task_id,
                    AgentCheckpointWrite.position,
                )
            )
            writes = [
                (w.task_id, w.channel, self.serde.loads_typed((w.value_format, w.value)))
                for w in written
            ]
        metadata: Any = row.details  # reason: LangGraph's own TypedDict, stored as JSON
        return CheckpointTuple(
            config=_config(run_id, row.checkpoint_id),
            checkpoint=self.serde.loads_typed((row.state_format, row.state)),
            metadata=metadata,
            parent_config=_config(run_id, row.parent_id) if row.parent_id else None,
            pending_writes=writes,
        )

    async def alist(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict[str, Any] | None = None,  # noqa: A002  # reason: LangGraph's signature
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ) -> AsyncIterator[CheckpointTuple]:
        """Only the newest state: the agent never goes back to an earlier step."""
        found = await self.aget_tuple(config) if config else None
        if found:
            yield found

    async def aput(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> RunnableConfig:
        """Save the state after a step."""
        run_id = _run_id(config)
        state_format, state = self.serde.dumps_typed(checkpoint)
        values = {
            "tenant_id": self._tenant_id,
            "parent_id": get_checkpoint_id(config),
            "state_format": state_format,
            "state": state,
            "details": get_serializable_checkpoint_metadata(config, metadata),
        }
        stmt = insert(AgentCheckpoint).values(
            run_id=run_id, checkpoint_id=checkpoint["id"], **values
        )
        async with self._open() as session:
            await session.execute(
                stmt.on_conflict_do_update(
                    index_elements=[AgentCheckpoint.run_id, AgentCheckpoint.checkpoint_id],
                    set_=values,
                )
            )
            await session.commit()
        return _config(run_id, checkpoint["id"])

    async def aput_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        """Save what a step wrote, so that it is not run twice."""
        rows = []
        for number, (channel, value) in enumerate(writes):
            value_format, stored = self.serde.dumps_typed(value)
            rows.append(
                {
                    "run_id": _run_id(config),
                    "checkpoint_id": get_checkpoint_id(config),
                    "task_id": task_id,
                    "position": WRITES_IDX_MAP.get(channel, number),
                    "tenant_id": self._tenant_id,
                    "channel": channel,
                    "value_format": value_format,
                    "value": stored,
                    "task_path": task_path,
                }
            )
        if not rows:
            return
        stmt = insert(AgentCheckpointWrite).values(rows)
        async with self._open() as session:
            await session.execute(
                stmt.on_conflict_do_update(
                    index_elements=["run_id", "checkpoint_id", "task_id", "position"],
                    set_={
                        name: stmt.excluded[name] for name in ("channel", "value_format", "value")
                    },
                )
            )
            await session.commit()

    async def adelete_thread(self, thread_id: str) -> None:
        """Forget the saved state of a finished run."""
        run_id = uuid.UUID(thread_id)
        async with self._open() as session:
            for table in (AgentCheckpointWrite, AgentCheckpoint):
                await session.execute(delete(table).where(table.run_id == run_id))
            await session.commit()


def _run_id(config: RunnableConfig) -> uuid.UUID:
    return uuid.UUID(config["configurable"]["thread_id"])


def _config(run_id: uuid.UUID, checkpoint_id: str) -> RunnableConfig:
    return {
        "configurable": {
            "thread_id": str(run_id),
            "checkpoint_ns": "",
            "checkpoint_id": checkpoint_id,
        }
    }
