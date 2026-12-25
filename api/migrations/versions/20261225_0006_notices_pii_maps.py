"""Notices and the encrypted map of masked personal details, isolated per tenant.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

from kaghaz.db.rls import drop_tenant_rls_sql, tenant_rls_sql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _owner_columns() -> list[sa.Column[object]]:
    return [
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
    ]


def upgrade() -> None:
    op.create_table(
        "notices",
        *_owner_columns(),
        sa.Column("status", sa.String(20), server_default="queued", nullable=False),
        sa.Column("language", sa.String(10), server_default="en", nullable=False),
        sa.Column("extracted", JSONB()),
        sa.Column("risk_level", sa.String(10)),
        sa.Column("error_code", sa.String(50)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("document_id"),
        sa.CheckConstraint(
            "status IN ('queued', 'processing', 'ready', 'failed')", name="status_valid"
        ),
        sa.CheckConstraint("language IN ('en', 'ur', 'roman_ur')", name="language_valid"),
        sa.CheckConstraint("risk_level IN ('low', 'medium', 'high')", name="risk_level_valid"),
        sa.CheckConstraint(
            "status <> 'ready' OR (extracted IS NOT NULL AND risk_level IS NOT NULL)",
            name="ready_is_complete",
        ),
    )
    op.create_table(
        "pii_maps",
        *_owner_columns(),
        sa.Column("placeholder", sa.String(40), nullable=False),
        sa.Column("value_encrypted", sa.LargeBinary(), nullable=False),
        sa.UniqueConstraint("document_id", "placeholder"),
    )
    for table in ("notices", "pii_maps"):
        for stmt in tenant_rls_sql(table):
            op.execute(stmt)
    op.execute("GRANT SELECT, INSERT, UPDATE ON notices TO kaghaz_app")
    # Replaced as a whole when a notice is read again, never edited.
    op.execute("GRANT SELECT, INSERT, DELETE ON pii_maps TO kaghaz_app")


def downgrade() -> None:
    for table in ("pii_maps", "notices"):
        for stmt in drop_tenant_rls_sql(table):
            op.execute(stmt)
        op.drop_table(table)
