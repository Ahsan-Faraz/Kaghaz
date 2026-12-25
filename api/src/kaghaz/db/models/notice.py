"""What was read from an uploaded notice."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from kaghaz.db.base import Base, CreatedAt, UUIDPrimaryKey


class Notice(UUIDPrimaryKey, CreatedAt, Base):
    """One notice per document. ``extracted`` holds placeholders, never personal details."""

    __tablename__ = "notices"

    tenant_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tenants.id", ondelete="CASCADE"))
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), unique=True
    )
    status: Mapped[str] = mapped_column(String(20), default="queued", server_default="queued")
    language: Mapped[str] = mapped_column(String(10), default="en", server_default="en")
    extracted: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    risk_level: Mapped[str | None] = mapped_column(String(10))
    error_code: Mapped[str | None] = mapped_column(String(50))
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())
