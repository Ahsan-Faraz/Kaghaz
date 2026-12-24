"""Answers reported as wrong, isolated per tenant.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

from kaghaz.db.rls import drop_tenant_rls_sql, tenant_rls_sql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_STAGES = "('source_data', 'search', 'tax_year', 'writing')"


def upgrade() -> None:
    op.create_table(
        "answer_feedback",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("answer_id", sa.Uuid(), nullable=False),
        sa.Column("reported_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("question_masked", sa.Text(), nullable=False),
        sa.Column("answer_masked", sa.Text(), nullable=False),
        sa.Column("comment_masked", sa.Text()),
        sa.Column("language", sa.String(10), nullable=False),
        sa.Column("tax_year", sa.Integer(), nullable=False),
        sa.Column("refusal", sa.String(30)),
        sa.Column("passages", JSONB(), nullable=False),
        sa.Column("status", sa.String(20), server_default="new", nullable=False),
        sa.Column("suggested_cause", sa.String(20)),
        sa.Column("confirmed_cause", sa.String(20)),
        sa.Column("correct_answer", sa.Text()),
        sa.Column("test_case", JSONB()),
        sa.Column("reviewed_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("tenant_id", "answer_id"),
        sa.CheckConstraint(
            "status IN ('new', 'confirmed', 'rejected', 'promoted')", name="status_valid"
        ),
        sa.CheckConstraint(f"suggested_cause IN {_STAGES}", name="suggested_cause_valid"),
        sa.CheckConstraint(f"confirmed_cause IN {_STAGES}", name="confirmed_cause_valid"),
        sa.CheckConstraint(
            "status NOT IN ('confirmed', 'promoted')"
            " OR (confirmed_cause IS NOT NULL AND test_case IS NOT NULL)",
            name="confirmed_is_complete",
        ),
    )
    for stmt in tenant_rls_sql("answer_feedback"):
        op.execute(stmt)
    op.execute("GRANT SELECT, INSERT, UPDATE ON answer_feedback TO kaghaz_app")


def downgrade() -> None:
    for stmt in drop_tenant_rls_sql("answer_feedback"):
        op.execute(stmt)
    op.drop_table("answer_feedback")
