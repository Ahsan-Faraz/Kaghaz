"""Retrievable passages with embeddings, numbering, validity period and line boxes."""

import uuid
from datetime import date
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import ARRAY, Computed, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from kaghaz.db.base import Base, UUIDPrimaryKey

EMBEDDING_DIM = 1024


class Chunk(UUIDPrimaryKey, Base):
    """One subsection or clause. ``text`` begins with the breadcrumb line.

    ``text_masked`` is what a model may see for tenant documents (milestone 8). It stays NULL
    for the public corpus, which holds published law only.
    """

    __tablename__ = "chunks"

    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE")
    )
    chunk_no: Mapped[int] = mapped_column(Integer)
    page_start: Mapped[int] = mapped_column(Integer)
    page_end: Mapped[int] = mapped_column(Integer)
    bboxes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    hierarchy: Mapped[dict[str, str]] = mapped_column(JSONB)
    text: Mapped[str] = mapped_column(Text)
    text_masked: Mapped[str | None] = mapped_column(Text)
    tsv: Mapped[str | None] = mapped_column(
        TSVECTOR, Computed("to_tsvector('english', text)", persisted=True), deferred=True
    )
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM), deferred=True)
    embedding_model: Mapped[str | None] = mapped_column(String(100))
    tax_year_from: Mapped[int | None] = mapped_column(Integer)
    tax_year_to: Mapped[int | None] = mapped_column(Integer)
    effective_from: Mapped[date | None]
    effective_to: Mapped[date | None]
    source_version: Mapped[str | None] = mapped_column(String(100))
    amended_by: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(Uuid()), default=list, server_default="{}"
    )
    token_count: Mapped[int] = mapped_column(Integer)
