"""Auth request/response models."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints

from kaghaz.modules.users.schemas import NormalisedEmail, Password, UserRead


class RegisterRequest(BaseModel):
    """Create an organisation and its first admin."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    tenant_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)
    ]
    email: NormalisedEmail
    password: Password


class RegisterResponse(BaseModel):
    """The created tenant id and admin user."""

    model_config = ConfigDict(frozen=True)

    user: UserRead


class LoginRequest(BaseModel):
    """Email + password login."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    email: NormalisedEmail
    password: Annotated[SecretStr, Field(min_length=1, max_length=128)]


class TokenResponse(BaseModel):
    """Access token for the Authorization header. The refresh token is set as an HttpOnly cookie."""

    model_config = ConfigDict(frozen=True)

    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105  # reason: not a secret
    expires_in: int
