"""Documents, their pages and the text lines (with bounding boxes) extracted from each page.

``tenant_id IS NULL`` marks the shared public law corpus (read by everyone, written only by the
``kaghaz_ingest`` role). ``pages`` and ``page_lines`` repeat ``tenant_id`` so RLS can filter them
without a join.
"""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import ARRAY, Boolean, Float, ForeignKey, Integer, LargeBinary, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from kaghaz.db.base import Base, CreatedAt, UUIDPrimaryKey


class Document(UUIDPrimaryKey, CreatedAt, Base):
    """An uploaded or corpus PDF. ``storage_key`` is internal and never returned by the API."""

    __tablename__ = "documents"

    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE")
    )
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    kind: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(300))
    source_url: Mapped[str | None] = mapped_column(String(500))
    source_version: Mapped[str | None] = mapped_column(String(100))
    storage_key: Mapped[str] = mapped_column(String(200))
    sha256: Mapped[bytes] = mapped_column(LargeBinary(32))
    size_bytes: Mapped[int] = mapped_column(Integer)
    language: Mapped[str | None] = mapped_column(String(10))
    published_at: Mapped[date | None]
    effective_from: Mapped[date | None]
    effective_to: Mapped[date | None]
    status: Mapped[str] = mapped_column(String(20))
    page_count: Mapped[int] = mapped_column(Integer)
    pages_processed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    error_code: Mapped[str | None] = mapped_column(String(50))
    indexed_at: Mapped[datetime | None]  # chunks and embeddings are complete
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class Page(UUIDPrimaryKey, Base):
    """One page: size in PDF points, whether OCR was needed, and Docling layout blocks."""

    __tablename__ = "pages"

    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE")
    )
    page_no: Mapped[int] = mapped_column(Integer)
    width: Mapped[float] = mapped_column(Float)
    height: Mapped[float] = mapped_column(Float)
    ocr_used: Mapped[bool] = mapped_column(Boolean)
    layout: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default="[]")
    tables: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default="[]")


class PageLine(UUIDPrimaryKey, Base):
    """A line of text with its bounding box ``[x0, y0, x1, y1]`` in PDF points, top-left origin."""

    __tablename__ = "page_lines"

    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE")
    )
    page_no: Mapped[int] = mapped_column(Integer)
    line_no: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(String)
    bbox: Mapped[list[float]] = mapped_column(ARRAY(Float, dimensions=1))
    font_size: Mapped[float | None] = mapped_column(Float)
    is_bold: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(10))
    confidence: Mapped[float | None] = mapped_column(Float)
