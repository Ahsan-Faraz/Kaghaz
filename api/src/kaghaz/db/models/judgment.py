"""Court judgments and their searchable passages.

They have tables of their own, apart from ``chunks``, so a search for the law can never return a
judgment or a firm's case file, and the law's word statistics do not depend on them.
``tenant_id IS NULL`` marks a published judgment that everyone may read.
"""

import uuid
from datetime import date
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import Computed, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from kaghaz.db.base import Base, UUIDPrimaryKey
from kaghaz.db.models.chunk import EMBEDDING_DIM


class Judgment(UUIDPrimaryKey, Base):
    """What is known about a case. Unknown facts stay empty; they are never guessed."""

    __tablename__ = "judgments"

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), unique=True
    )
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE")
    )
    court: Mapped[str | None] = mapped_column(String(40))
    case_no: Mapped[str | None] = mapped_column(String(80))
    decided_on: Mapped[date | None]
    # [{"law": "income_tax" | null, "number": "122", "count": 14}], most mentioned first
    sections: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default="[]")
    topics: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list, server_default="{}")
    note: Mapped[str | None] = mapped_column(String(300))  # e.g. overturned by a later judgment
    checked: Mapped[bool] = mapped_column(default=False, server_default="false")  # by a person
    pages: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))  # the court's own words


class JudgmentPassage(UUIDPrimaryKey, Base):
    """A few paragraphs of a judgment. ``text`` begins with the name of the case.

    ``text_masked`` is what the search model reads of a firm's own file. It is empty for published
    judgments, whose files are cleaned before they are stored.
    """

    __tablename__ = "judgment_passages"

    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tenants.id", ondelete="CASCADE")
    )
    passage_no: Mapped[int] = mapped_column(Integer)
    paragraph: Mapped[str | None] = mapped_column(String(10))
    page_start: Mapped[int] = mapped_column(Integer)
    page_end: Mapped[int] = mapped_column(Integer)
    bboxes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    text: Mapped[str] = mapped_column(Text)
    text_masked: Mapped[str | None] = mapped_column(Text)
    tsv: Mapped[str | None] = mapped_column(
        TSVECTOR, Computed("to_tsvector('english', text)", persisted=True), deferred=True
    )
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM), deferred=True)
    embedding_model: Mapped[str | None] = mapped_column(String(100))
    token_count: Mapped[int] = mapped_column(Integer)
