"""Auth queries: the pre-tenant login lookup and refresh-token storage."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.db.models import RefreshToken, User

_LOOKUP = text(
    "SELECT id, tenant_id, role, password_hash, is_active FROM kaghaz_auth_user_by_email(:email)"
)


@dataclass(frozen=True, slots=True)
class LoginCandidate:
    """Fields needed to authenticate, read via the SECURITY DEFINER lookup."""

    user_id: UUID
    tenant_id: UUID
    role: str
    password_hash: str
    is_active: bool


async def find_login_candidate(session: AsyncSession, email: str) -> LoginCandidate | None:
    """Look a user up by email before any tenant is known (bypasses RLS narrowly, by design)."""
    row = (await session.execute(_LOOKUP, {"email": email})).first()
    if row is None:
        return None
    return LoginCandidate(
        user_id=row.id,
        tenant_id=row.tenant_id,
        role=row.role,
        password_hash=row.password_hash,
        is_active=row.is_active,
    )


def add_refresh_token(session: AsyncSession, token: RefreshToken) -> None:
    """Stage a newly issued refresh token."""
    session.add(token)


async def get_refresh_token_for_update(
    session: AsyncSession, token_hash: bytes
) -> RefreshToken | None:
    """Lock the token row so concurrent refreshes serialise."""
    stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
    return (await session.scalars(stmt)).first()


async def revoke_family(session: AsyncSession, family_id: UUID, now: datetime) -> None:
    """Revoke every live token in a login family."""
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def revoke_user(session: AsyncSession, user_id: UUID, now: datetime) -> None:
    """Revoke every live token of a user, on all devices."""
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def set_password_hash(session: AsyncSession, user_id: UUID, password_hash: str) -> None:
    """Replace a stored hash (used when Argon2 parameters change)."""
    await session.execute(
        update(User).where(User.id == user_id).values(password_hash=password_hash)
    )
