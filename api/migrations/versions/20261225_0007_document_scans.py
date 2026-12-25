"""Injection scan of every upload and the admin's decision, isolated per tenant.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

from kaghaz.db.rls import drop_tenant_rls_sql, tenant_rls_sql

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "document_scans",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "document_id",
            sa.Uuid(),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("findings", JSONB(), server_default="[]", nullable=False),
        sa.Column("reviewed_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("document_id"),
        sa.CheckConstraint(
            "status IN ('clean', 'held', 'released', 'rejected')", name="status_valid"
        ),
    )
    for stmt in tenant_rls_sql("document_scans"):
        op.execute(stmt)
    op.execute("GRANT SELECT, INSERT, UPDATE ON document_scans TO kaghaz_app")


def downgrade() -> None:
    for stmt in drop_tenant_rls_sql("document_scans"):
        op.execute(stmt)
    op.drop_table("document_scans")
