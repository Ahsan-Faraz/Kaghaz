"""Agent runs, their saved state, and the append-only record of tool calls.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

from kaghaz.db.rls import drop_tenant_rls_sql, tenant_rls_sql

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = ("agent_runs", "tool_calls", "agent_checkpoints", "agent_checkpoint_writes")


def _owned_by(table: str, name: str, *, nullable: bool = False, **kwargs: object) -> sa.Column:  # type: ignore[type-arg]
    on_delete = "SET NULL" if name == "approved_by" else "CASCADE"
    key = sa.ForeignKey(f"{table}.id", ondelete=on_delete)
    return sa.Column(name, sa.Uuid(), key, nullable=nullable, **kwargs)  # type: ignore[arg-type]


def _time(name: str) -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "agent_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _owned_by("tenants", "tenant_id", index=True),
        _owned_by("users", "user_id", index=True),
        _owned_by("notices", "notice_id", nullable=True, index=True),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("waiting_for", sa.String(40)),
        sa.Column("result", JSONB()),
        _time("created_at"),
        _time("updated_at"),
        sa.CheckConstraint(
            "status IN ('running', 'waiting', 'interrupted', 'done')", name="status_valid"
        ),
        sa.CheckConstraint(
            "(status = 'waiting') = (waiting_for IS NOT NULL)", name="waiting_names_a_tool"
        ),
        sa.CheckConstraint("status <> 'done' OR result IS NOT NULL", name="done_has_a_result"),
    )
    op.create_table(
        "tool_calls",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _owned_by("tenants", "tenant_id", index=True),
        _owned_by("agent_runs", "run_id", index=True),
        sa.Column("step_no", sa.Integer(), nullable=False),
        sa.Column("tool", sa.String(40), nullable=False),
        sa.Column("args", JSONB(), nullable=False),
        sa.Column("allowed", sa.Boolean(), nullable=False),
        _owned_by("users", "approved_by", nullable=True),
        sa.Column("outcome", sa.String(20), nullable=False),
        sa.Column("result_summary", sa.Text(), nullable=False),
        _time("created_at"),
        sa.CheckConstraint(
            "outcome IN ('done', 'failed', 'refused', 'declined')", name="outcome_valid"
        ),
    )
    op.create_table(
        "agent_checkpoints",
        _owned_by("agent_runs", "run_id", primary_key=True),
        sa.Column("checkpoint_id", sa.String(64), primary_key=True),
        _owned_by("tenants", "tenant_id", index=True),
        sa.Column("parent_id", sa.String(64)),
        sa.Column("state_format", sa.String(20), nullable=False),
        sa.Column("state", sa.LargeBinary(), nullable=False),
        sa.Column("details", JSONB(), nullable=False),
    )
    op.create_table(
        "agent_checkpoint_writes",
        _owned_by("agent_runs", "run_id", primary_key=True),
        sa.Column("checkpoint_id", sa.String(64), primary_key=True),
        sa.Column("task_id", sa.String(64), primary_key=True),
        sa.Column("position", sa.Integer(), primary_key=True, autoincrement=False),
        _owned_by("tenants", "tenant_id", index=True),
        sa.Column("channel", sa.String(100), nullable=False),
        sa.Column("value_format", sa.String(20), nullable=False),
        sa.Column("value", sa.LargeBinary(), nullable=False),
        sa.Column("task_path", sa.Text(), nullable=False),
    )
    for table in _TABLES:
        for stmt in tenant_rls_sql(table):
            op.execute(stmt)
    op.execute("GRANT SELECT, INSERT, UPDATE ON agent_runs TO kaghaz_app")
    op.execute("GRANT SELECT, INSERT ON tool_calls TO kaghaz_app")  # append-only
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON agent_checkpoints, agent_checkpoint_writes "
        "TO kaghaz_app"
    )


def downgrade() -> None:
    for table in reversed(_TABLES):
        for stmt in drop_tenant_rls_sql(table):
            op.execute(stmt)
        op.drop_table(table)
