"""Document request/response models. Storage keys and hashes never leave the API."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field

from kaghaz.core.enums import DocumentKind, DocumentStatus, TextSource


class DocumentRead(BaseModel):
    """A document as shown in the library."""

    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: UUID
    tenant_id: UUID | None = Field(exclude=True)
    kind: DocumentKind
    title: str
    status: DocumentStatus
    page_count: int
    pages_processed: int
    source_url: str | None
    source_version: str | None
    language: str | None
    published_at: date | None
    effective_from: date | None
    effective_to: date | None
    error_code: str | None
    created_at: datetime
    updated_at: datetime
    indexed_at: datetime | None = Field(exclude=True)

    @computed_field  # type: ignore[prop-decorator]  # reason: pydantic computed_field on property
    @property
    def is_public(self) -> bool:
        """True for the shared law corpus."""
        return self.tenant_id is None

    @computed_field  # type: ignore[prop-decorator]  # reason: pydantic computed_field on property
    @property
    def is_searchable(self) -> bool:
        """True once a search can find it. Notices are never searched."""
        return self.indexed_at is not None


class PageRead(BaseModel):
    """Page geometry (PDF points) and layout regions."""

    model_config = ConfigDict(from_attributes=True, frozen=True)

    page_no: int
    width: float
    height: float
    ocr_used: bool
    layout: list[dict[str, object]]


class LineRead(BaseModel):
    """A text line with its top-left-origin bounding box."""

    model_config = ConfigDict(from_attributes=True, frozen=True)

    line_no: int
    text: str
    bbox: list[float]
    source: TextSource
    confidence: float | None
    font_size: float | None
    is_bold: bool


DocumentScope = Literal["all", "public", "tenant"]
