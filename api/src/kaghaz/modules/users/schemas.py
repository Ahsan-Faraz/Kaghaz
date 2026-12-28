"""User request/response models."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    model_validator,
)

from kaghaz.core.enums import Role

# Bounded: Argon2 cost grows with input, and very long passwords are a DoS vector.
Password = Annotated[SecretStr, Field(min_length=12, max_length=128)]
NormalisedEmail = Annotated[EmailStr, AfterValidator(lambda v: v.lower())]


class UserRead(BaseModel):
    """Public view of a user (never includes the password hash)."""

    model_config = ConfigDict(from_attributes=True, frozen=True)

    id: UUID
    tenant_id: UUID
    email: str
    role: Role
    is_active: bool
    created_at: datetime


class UserCreate(BaseModel):
    """Admin creates a user in their own tenant."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    email: NormalisedEmail
    password: Password
    role: Role = Role.VIEWER


class UserUpdate(BaseModel):
    """What an admin may change about someone else. Fields left out stay as they are."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    role: Role | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _something_to_change(self) -> UserUpdate:
        if self.role is None and self.is_active is None:
            raise ValueError("Give a role, is_active, or both.")
        return self
