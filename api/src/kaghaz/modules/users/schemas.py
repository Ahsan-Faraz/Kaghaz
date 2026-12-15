"""User request/response models."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, SecretStr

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
