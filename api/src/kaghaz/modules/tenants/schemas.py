"""Tenant response models."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class TenantRead(BaseModel):
    """Public view of a tenant."""

    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: UUID
    name: str
    created_at: datetime
