"""Documents, pages and page_lines with RLS (public corpus readable, never tenant-writable).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

from kaghaz.db.rls import drop_tenant_rls_sql, ingest_role_rls_sql, tenant_rls_sql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TS = sa.DateTime(timezone=True)
_TABLES = ("documents", "pages", "page_lines")


def _tenant_fk() -> sa.Column[sa.Uuid]:
    return sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id", ondelete="CASCADE"))


def _doc_fk() -> sa.Column[sa.Uuid]:
    return sa.Column(
        "document_id",
        sa.Uuid(),
        sa.ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
    )


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _tenant_fk(),
        sa.Column("uploaded_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("source_url", sa.String(500)),
        sa.Column("source_version", sa.String(100)),
        sa.Column("storage_key", sa.String(200), nullable=False),
        sa.Column("sha256", sa.LargeBinary(32), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("language", sa.String(10)),
        sa.Column("published_at", sa.Date()),
        sa.Column("effective_from", sa.Date()),
        sa.Column("effective_to", sa.Date()),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("pages_processed", sa.Integer(), server_default="0", nullable=False),
        sa.Column("error_code", sa.String(50)),
        sa.Column("created_at", _TS, server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", _TS, server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('law', 'sro', 'circular', 'finance_act', 'notice')", name="kind_valid"
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'processing', 'ready', 'quarantined', 'failed')",
            name="status_valid",
        ),
        sa.CheckConstraint("page_count >= 1", name="page_count_positive"),
    )
    # Duplicate detection per owner; NULLS NOT DISTINCT makes the public corpus one owner too.
    op.execute(
        "CREATE UNIQUE INDEX uq_documents_tenant_id_sha256 ON documents "
        "(tenant_id, sha256) NULLS NOT DISTINCT"
    )
    op.create_index("ix_documents_tenant_id_kind", "documents", ["tenant_id", "kind"])

    op.create_table(
        "pages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _doc_fk(),
        _tenant_fk(),
        sa.Column("page_no", sa.Integer(), nullable=False),
        sa.Column("width", sa.Float(), nullable=False),
        sa.Column("height", sa.Float(), nullable=False),
        sa.Column("ocr_used", sa.Boolean(), nullable=False),
        sa.Column("layout", JSONB(), server_default="[]", nullable=False),
        sa.UniqueConstraint("document_id", "page_no", name="uq_pages_document_id_page_no"),
    )

    op.create_table(
        "page_lines",
        sa.Column("id", sa.Uuid(), primary_key=True),
        _doc_fk(),
        _tenant_fk(),
        sa.Column("page_no", sa.Integer(), nullable=False),
        sa.Column("line_no", sa.Integer(), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("bbox", ARRAY(sa.Float(), dimensions=1), nullable=False),
        sa.Column("font_size", sa.Float()),
        sa.Column("is_bold", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("source", sa.String(10), nullable=False),
        sa.Column("confidence", sa.Float()),
        sa.CheckConstraint("cardinality(bbox) = 4", name="bbox_four_points"),
        sa.CheckConstraint("source IN ('pdf', 'ocr')", name="source_valid"),
    )
    op.create_index(
        "ix_page_lines_document_id_page_no_line_no",
        "page_lines",
        ["document_id", "page_no", "line_no"],
    )

    for table in _TABLES:
        for stmt in tenant_rls_sql(table, public_read=True):
            op.execute(stmt)
        op.execute(ingest_role_rls_sql(table))

    op.execute("GRANT SELECT, INSERT, UPDATE ON documents TO kaghaz_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON pages, page_lines TO kaghaz_app")
    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON documents, pages, page_lines TO kaghaz_ingest"
    )


def downgrade() -> None:
    for table in reversed(_TABLES):
        for stmt in drop_tenant_rls_sql(table):
            op.execute(stmt)
    op.drop_table("page_lines")
    op.drop_table("pages")
    op.drop_table("documents")
