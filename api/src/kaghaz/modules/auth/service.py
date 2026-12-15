"""Registration, login, refresh-token rotation (with reuse detection) and logout."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.config import Settings
from kaghaz.core.enums import AuditAction, Role
from kaghaz.core.errors import ConflictError, ForbiddenError, UnauthenticatedError
from kaghaz.core.principal import Principal
from kaghaz.core.types import TenantId, UserId
from kaghaz.db.models import RefreshToken, Tenant, User
from kaghaz.db.rls import switch_tenant
from kaghaz.modules.audit.service import record
from kaghaz.modules.auth import repository
from kaghaz.modules.auth.schemas import LoginRequest, RegisterRequest
from kaghaz.modules.users.schemas import UserRead
from kaghaz.security import ratelimit
from kaghaz.security.passwords import hash_password_async, verify_password_async
from kaghaz.security.ratelimit import RateLimiter
from kaghaz.security.tokens import (
    create_access_token,
    hash_refresh_token,
    jwt_config,
    new_refresh_token,
)

log = structlog.get_logger(__name__)
_INVALID = "Invalid email or password."


@dataclass(frozen=True, slots=True)
class IssuedTokens:
    """Tokens handed back to the router (refresh goes into a cookie, never the body)."""

    access_token: str
    expires_in: int
    refresh_token: str


async def register(
    session: AsyncSession,
    settings: Settings,
    limiter: RateLimiter,
    *,
    ip: str,
    data: RegisterRequest,
) -> UserRead:
    """Create a tenant and its first admin user."""
    if not settings.allow_signup:
        raise ForbiddenError("Self-service registration is disabled.")
    await limiter.hit("register:ip", ratelimit.key_part(ip), ratelimit.REGISTER_PER_IP)

    tenant_id = uuid.uuid7()
    await switch_tenant(session, tenant_id)  # RLS: inserts must match the session tenant
    user = User(
        tenant_id=tenant_id,
        email=data.email,
        password_hash=await hash_password_async(data.password.get_secret_value()),
        role=Role.ADMIN.value,
    )
    session.add(Tenant(id=tenant_id, name=data.tenant_name))
    await session.flush()
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError("Registration failed for these details.") from exc
    record(
        session,
        tenant_id=tenant_id,
        user_id=user.id,
        action=AuditAction.TENANT_REGISTERED,
        target=f"tenant:{tenant_id}",
    )
    await session.commit()
    return UserRead.model_validate(user)


async def login(
    session: AsyncSession, settings: Settings, limiter: RateLimiter, *, ip: str, data: LoginRequest
) -> IssuedTokens:
    """Verify credentials and start a new refresh-token family."""
    await limiter.hit("login:ip", ratelimit.key_part(ip), ratelimit.LOGIN_PER_IP)
    await limiter.hit("login:acct", ratelimit.key_part(data.email), ratelimit.LOGIN_PER_ACCOUNT)

    candidate = await repository.find_login_candidate(session, data.email)
    usable = candidate if candidate is not None and candidate.is_active else None
    ok, needs_rehash = await verify_password_async(
        usable.password_hash if usable else None, data.password.get_secret_value()
    )
    if candidate is not None:
        await switch_tenant(session, candidate.tenant_id)
    if not ok or usable is None:
        if candidate is not None:
            record(
                session,
                tenant_id=candidate.tenant_id,
                user_id=candidate.user_id,
                action=AuditAction.LOGIN_FAILED,
            )
            await session.commit()
        log.info("login_failed")
        raise UnauthenticatedError(_INVALID)

    if needs_rehash:
        new_hash = await hash_password_async(data.password.get_secret_value())
        await repository.set_password_hash(session, usable.user_id, new_hash)
    principal = Principal(UserId(usable.user_id), TenantId(usable.tenant_id), Role(usable.role))
    tokens = _issue(session, settings, principal, family_id=uuid.uuid7())
    record(
        session,
        tenant_id=usable.tenant_id,
        user_id=usable.user_id,
        action=AuditAction.LOGIN_SUCCEEDED,
    )
    await session.commit()
    return tokens


async def refresh(
    session: AsyncSession,
    settings: Settings,
    limiter: RateLimiter,
    *,
    ip: str,
    raw_token: str | None,
) -> IssuedTokens:
    """Rotate a refresh token. Presenting an already-used token revokes the whole family."""
    await limiter.hit("refresh:ip", ratelimit.key_part(ip), ratelimit.REFRESH_PER_IP)
    if not raw_token:
        raise UnauthenticatedError
    now = datetime.now(UTC)
    stored = await repository.get_refresh_token_for_update(session, hash_refresh_token(raw_token))
    if stored is None:
        raise UnauthenticatedError
    await switch_tenant(session, stored.tenant_id)

    if stored.revoked_at is not None or stored.rotated_at is not None:
        await repository.revoke_family(session, stored.family_id, now)
        record(
            session,
            tenant_id=stored.tenant_id,
            user_id=stored.user_id,
            action=AuditAction.REFRESH_REUSE_DETECTED,
            target=f"family:{stored.family_id}",
        )
        await session.commit()
        log.warning("refresh_token_reuse_detected", family_id=str(stored.family_id))
        raise UnauthenticatedError
    if stored.expires_at <= now:
        raise UnauthenticatedError

    user = await session.get(User, stored.user_id)
    if user is None or not user.is_active:
        await repository.revoke_family(session, stored.family_id, now)
        await session.commit()
        raise UnauthenticatedError

    stored.rotated_at = now
    principal = Principal(UserId(user.id), TenantId(user.tenant_id), Role(user.role))
    tokens = _issue(session, settings, principal, family_id=stored.family_id)
    await session.commit()
    return tokens


async def logout(session: AsyncSession, *, raw_token: str | None) -> None:
    """Revoke the caller's refresh-token family. Idempotent."""
    if not raw_token:
        return
    stored = await repository.get_refresh_token_for_update(session, hash_refresh_token(raw_token))
    if stored is None:
        return
    await switch_tenant(session, stored.tenant_id)
    await repository.revoke_family(session, stored.family_id, datetime.now(UTC))
    record(session, tenant_id=stored.tenant_id, user_id=stored.user_id, action=AuditAction.LOGOUT)
    await session.commit()


def _issue(
    session: AsyncSession, settings: Settings, principal: Principal, *, family_id: uuid.UUID
) -> IssuedTokens:
    config = jwt_config(settings)
    raw, digest = new_refresh_token()
    repository.add_refresh_token(
        session,
        RefreshToken(
            user_id=principal.user_id,
            tenant_id=principal.tenant_id,
            family_id=family_id,
            token_hash=digest,
            expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_days),
        ),
    )
    return IssuedTokens(
        access_token=create_access_token(principal, config),
        expires_in=int(config.ttl.total_seconds()),
        refresh_token=raw,
    )
