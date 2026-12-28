"""Reports about tasks: the steps taken, and the notice they were about.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COMPLETE = (
    "status NOT IN ('confirmed', 'promoted')"
    " OR (confirmed_cause IS NOT NULL AND test_case IS NOT NULL)"
)
# A notice is private, so a mistake about one never becomes a test case.
_COMPLETE_OR_NOTICE = (
    "status NOT IN ('confirmed', 'promoted')"
    " OR (confirmed_cause IS NOT NULL AND (test_case IS NULL) = (notice_id IS NOT NULL))"
)


def upgrade() -> None:
    op.add_column("answer_feedback", sa.Column("steps", JSONB()))
    op.add_column(
        "answer_feedback",
        sa.Column("notice_id", sa.Uuid(), sa.ForeignKey("notices.id", ondelete="CASCADE")),
    )
    op.create_index(op.f("ix_answer_feedback_notice_id"), "answer_feedback", ["notice_id"])
    op.drop_constraint("confirmed_is_complete", "answer_feedback", type_="check")
    op.create_check_constraint("confirmed_is_complete", "answer_feedback", _COMPLETE_OR_NOTICE)


def downgrade() -> None:
    op.execute("DELETE FROM answer_feedback WHERE steps IS NOT NULL")
    op.drop_constraint("confirmed_is_complete", "answer_feedback", type_="check")
    op.create_check_constraint("confirmed_is_complete", "answer_feedback", _COMPLETE)
    op.drop_index(op.f("ix_answer_feedback_notice_id"), "answer_feedback")
    op.drop_column("answer_feedback", "notice_id")
    op.drop_column("answer_feedback", "steps")
