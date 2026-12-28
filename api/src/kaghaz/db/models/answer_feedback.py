"""Answers reported as wrong, and what a reviewer decided about them."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from kaghaz.db.base import Base, CreatedAt, UUIDPrimaryKey


class AnswerFeedback(UUIDPrimaryKey, CreatedAt, Base):
    """One reported answer. Texts are masked before they get here."""

    __tablename__ = "answer_feedback"
    __table_args__ = (UniqueConstraint("tenant_id", "answer_id"),)

    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    answer_id: Mapped[uuid.UUID]  # of a chat answer, or the id of the agent run
    reported_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    question_masked: Mapped[str] = mapped_column(Text)
    answer_masked: Mapped[str] = mapped_column(Text)
    comment_masked: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(10))
    tax_year: Mapped[int] = mapped_column(Integer)
    refusal: Mapped[str | None] = mapped_column(String(30))
    passages: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    steps: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB(none_as_null=True))  # of a run
    notice_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("notices.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(20), default="new", server_default="new")
    suggested_cause: Mapped[str | None] = mapped_column(String(20))
    confirmed_cause: Mapped[str | None] = mapped_column(String(20))
    correct_answer: Mapped[str | None] = mapped_column(Text)
    test_case: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None]
