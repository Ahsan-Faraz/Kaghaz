"""Judgments and their passages: published ones for everyone, case files per tenant.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR

from kaghaz.db.rls import drop_tenant_rls_sql, ingest_role_rls_sql, tenant_rls_sql

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KINDS = "'law', 'sro', 'circular', 'finance_act', 'notice'"
_TABLES = ("judgments", "judgment_passages")


def _owner_columns() -> list[sa.Column[object]]:
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "document_id",
            sa.Uuid(),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), index=True
        ),
    ]


def upgrade() -> None:
    op.drop_constraint("kind_valid", "documents", type_="check")
    op.create_check_constraint("kind_valid", "documents", f"kind IN ({_KINDS}, 'judgment')")
    op.create_table(
        "judgments",
        *_owner_columns(),
        sa.Column("court", sa.String(40)),
        sa.Column("case_no", sa.String(80)),
        sa.Column("decided_on", sa.Date()),
        sa.Column("sections", JSONB(), server_default="[]", nullable=False),
        sa.Column("topics", ARRAY(sa.String(40)), server_default="{}", nullable=False),
        sa.Column("note", sa.String(300)),
        sa.Column("checked", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("pages", ARRAY(sa.Integer())),
        sa.UniqueConstraint("document_id"),
    )
    op.create_table(
        "judgment_passages",
        *_owner_columns(),
        sa.Column("passage_no", sa.Integer(), nullable=False),
        sa.Column("paragraph", sa.String(10)),
        sa.Column("page_start", sa.Integer(), nullable=False),
        sa.Column("page_end", sa.Integer(), nullable=False),
        sa.Column("bboxes", JSONB(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("text_masked", sa.Text()),
        sa.Column("tsv", TSVECTOR(), sa.Computed("to_tsvector('english', text)", persisted=True)),
        sa.Column("embedding", Vector(1024)),
        sa.Column("embedding_model", sa.String(100)),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.UniqueConstraint("document_id", "passage_no"),
        sa.CheckConstraint("page_end >= page_start", name="page_range_valid"),
        sa.CheckConstraint(
            "(embedding IS NULL) = (embedding_model IS NULL)", name="embedding_has_model"
        ),
        # A firm's text is only embedded in its masked form.
        sa.CheckConstraint(
            "tenant_id IS NULL OR text_masked IS NOT NULL", name="case_file_is_masked"
        ),
    )
    op.create_index("ix_judgments_sections", "judgments", ["sections"], postgresql_using="gin")
    op.create_index("ix_judgments_topics", "judgments", ["topics"], postgresql_using="gin")
    op.create_index(
        "ix_judgment_passages_tsv", "judgment_passages", ["tsv"], postgresql_using="gin"
    )
    op.create_index(
        "ix_judgment_passages_embedding",
        "judgment_passages",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    for table in _TABLES:
        for stmt in tenant_rls_sql(table, public_read=True):
            op.execute(stmt)
        op.execute(ingest_role_rls_sql(table))
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO kaghaz_app, kaghaz_ingest")


def downgrade() -> None:
    for table in reversed(_TABLES):
        for stmt in drop_tenant_rls_sql(table):
            op.execute(stmt)
        op.drop_table(table)
    op.drop_constraint("kind_valid", "documents", type_="check")
    op.create_check_constraint("kind_valid", "documents", f"kind IN ({_KINDS})")
