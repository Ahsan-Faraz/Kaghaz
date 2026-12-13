"""Access tokens (short-lived JWT) and refresh tokens (opaque, rotated, hashed at rest)."""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt

from kaghaz.core.config import Settings
from kaghaz.core.enums import Role
from kaghaz.core.errors import UnauthenticatedError
from kaghaz.core.principal import Principal
from kaghaz.core.types import TenantId, UserId

_ALGORITHM = "HS256"  # pinned: the token header's `alg` is never trusted
_REQUIRED_CLAIMS = ["sub", "tid", "role", "iat", "exp", "iss", "aud", "jti"]


@dataclass(frozen=True, slots=True)
class JwtConfig:
    """Signing parameters (built from Settings by the caller)."""

    secret: str
    issuer: str
    audience: str
    ttl: timedelta


def jwt_config(settings: Settings) -> JwtConfig:
    """Build signing parameters from settings."""
    return JwtConfig(
        secret=settings.jwt_secret.get_secret_value(),
        issuer=settings.jwt_issuer,
        audience=settings.jwt_audience,
        ttl=timedelta(minutes=settings.access_token_minutes),
    )


def create_access_token(
    principal: Principal, config: JwtConfig, *, now: datetime | None = None
) -> str:
    """Issue a signed access token for a principal."""
    issued = now or datetime.now(UTC)
    claims: dict[str, Any] = {
        "sub": str(principal.user_id),
        "tid": str(principal.tenant_id),
        "role": principal.role.value,
        "iat": issued,
        "exp": issued + config.ttl,
        "iss": config.issuer,
        "aud": config.audience,
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(claims, config.secret, algorithm=_ALGORITHM)


def decode_access_token(token: str, config: JwtConfig) -> Principal:
    """Verify signature, expiry, issuer and audience; return the principal.

    Raises:
        UnauthenticatedError: on any verification failure (details are not leaked).
    """
    try:
        claims = jwt.decode(
            token,
            config.secret,
            algorithms=[_ALGORITHM],
            audience=config.audience,
            issuer=config.issuer,
            options={"require": _REQUIRED_CLAIMS},
        )
        return Principal(
            user_id=UserId(uuid.UUID(claims["sub"])),
            tenant_id=TenantId(uuid.UUID(claims["tid"])),
            role=Role(claims["role"]),
        )
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise UnauthenticatedError from exc


def new_refresh_token() -> tuple[str, bytes]:
    """Return ``(raw_token, sha256_digest)``. Only the digest is stored."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_refresh_token(raw)


def hash_refresh_token(raw: str) -> bytes:
    """SHA-256 of a refresh token (high-entropy input, so a fast hash is appropriate)."""
    return hashlib.sha256(raw.encode()).digest()
