"""API key request/response models."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ApiKeyCreate(BaseModel):
    """A new key. It can only read, and by default only published law."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1, max_length=100, description="Where the key is used")
    reads_notices: bool = Field(
        default=False,
        description="Also show this program the notices of the firm, with personal details "
        "replaced by placeholders. What it reads leaves Kaghaz.",
    )
    expires_in_days: int = Field(default=365, ge=1, le=365)


class ApiKeyRead(BaseModel):
    """A key in a list. The key itself cannot be shown again."""

    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: UUID
    name: str
    reads_notices: bool
    created_at: datetime
    expires_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None


class ApiKeyCreated(ApiKeyRead):
    """The only response that holds the key."""

    key: str
