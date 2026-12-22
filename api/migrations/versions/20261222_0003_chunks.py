"""Chunks with embeddings, full-text vector and RLS; documents.indexed_at.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR

from kaghaz.db.rls import drop_tenant_rls_sql, ingest_role_rls_sql, tenant_rls_sql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("indexed_at", sa.DateTime(timezone=True)))
    op.create_table(
        "chunks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "document_id",
            sa.Uuid(),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id", ondelete="CASCADE")),
        sa.Column("chunk_no", sa.Integer(), nullable=False),
        sa.Column("page_start", sa.Integer(), nullable=False),
        sa.Column("page_end", sa.Integer(), nullable=False),
        sa.Column("bboxes", JSONB(), nullable=False),
        sa.Column("hierarchy", JSONB(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("text_masked", sa.Text()),
        sa.Column("tsv", TSVECTOR(), sa.Computed("to_tsvector('english', text)", persisted=True)),
        sa.Column("embedding", Vector(1024)),
        sa.Column("embedding_model", sa.String(100)),
        sa.Column("tax_year_from", sa.Integer()),
        sa.Column("tax_year_to", sa.Integer()),
        sa.Column("effective_from", sa.Date()),
        sa.Column("effective_to", sa.Date()),
        sa.Column("source_version", sa.String(100)),
        sa.Column("amended_by", ARRAY(sa.Uuid()), server_default="{}", nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.UniqueConstraint("document_id", "chunk_no", name="uq_chunks_document_id_chunk_no"),
        sa.CheckConstraint("page_end >= page_start", name="page_range_valid"),
        sa.CheckConstraint(
            "(embedding IS NULL) = (embedding_model IS NULL)", name="embedding_has_model"
        ),
    )
    op.create_index(
        "ix_chunks_tax_year_from_tax_year_to", "chunks", ["tax_year_from", "tax_year_to"]
    )
    op.create_index("ix_chunks_tsv", "chunks", ["tsv"], postgresql_using="gin")
    op.create_index(
        "ix_chunks_embedding",
        "chunks",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )
    for stmt in tenant_rls_sql("chunks", public_read=True):
        op.execute(stmt)
    op.execute(ingest_role_rls_sql("chunks"))
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON chunks TO kaghaz_app, kaghaz_ingest")


def downgrade() -> None:
    for stmt in drop_tenant_rls_sql("chunks"):
        op.execute(stmt)
    op.drop_table("chunks")
    op.drop_column("documents", "indexed_at")
