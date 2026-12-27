"""Pydantic request and response models for admin."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from kaghaz.core.enums import DocumentKind, DocumentStatus, ScanStatus


class FindingRead(BaseModel):
    """Text that looks planted. ``excerpt`` is untrusted: show it as plain text."""

    model_config = ConfigDict(frozen=True)

    rule: str
    page_no: int
    excerpt: str


class HeldDocument(BaseModel):
    """An upload that was stopped, and why."""

    model_config = ConfigDict(frozen=True)

    document_id: UUID
    title: str
    kind: DocumentKind
    document_status: DocumentStatus
    scan_status: ScanStatus
    findings: list[FindingRead]
    held_at: datetime
    reviewed_at: datetime | None
