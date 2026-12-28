"""Audit log response models."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from kaghaz.core.enums import AuditAction


class AuditEntryRead(BaseModel):
    """One audit log entry."""

    model_config = ConfigDict(frozen=True)

    id: UUID
    user_id: UUID | None
    user_email: str | None  # None: a program with an API key, or a deleted user
    action: AuditAction
    target: str | None
    created_at: datetime
