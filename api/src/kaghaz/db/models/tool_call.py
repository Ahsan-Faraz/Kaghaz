"""Append-only record of what the agent did (no UPDATE/DELETE grants for the app role)."""

import uuid
from typing import Any

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from kaghaz.db.base import Base, CreatedAt, UUIDPrimaryKey


class ToolCall(UUIDPrimaryKey, CreatedAt, Base):
    """One settled tool call. Arguments and summary hold placeholders, never personal details."""

    __tablename__ = "tool_calls"

    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agent_runs.id", ondelete="CASCADE"))
    step_no: Mapped[int]
    tool: Mapped[str] = mapped_column(String(40))
    args: Mapped[dict[str, Any]] = mapped_column(JSONB)
    allowed: Mapped[bool]
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    outcome: Mapped[str] = mapped_column(String(20))
    result_summary: Mapped[str] = mapped_column(Text)
