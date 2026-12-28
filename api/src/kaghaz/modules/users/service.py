"""User use-cases."""

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import AuditAction
from kaghaz.core.errors import ConflictError, ForbiddenError, NotFoundError
from kaghaz.core.pagination import Page
from kaghaz.core.principal import Principal
from kaghaz.db.base import utcnow
from kaghaz.db.models import User
from kaghaz.modules.api_keys import repository as api_keys
from kaghaz.modules.audit.service import record
from kaghaz.modules.auth import repository as auth
from kaghaz.modules.users import repository
from kaghaz.modules.users.schemas import UserCreate, UserRead, UserUpdate
from kaghaz.security.passwords import hash_password_async


async def get_me(session: AsyncSession, principal: Principal) -> UserRead:
    """The calling user."""
    user = await repository.get(session, principal.user_id)
    if user is None:
        raise NotFoundError
    return UserRead.model_validate(user)


async def list_users(session: AsyncSession, *, limit: int, cursor: UUID | None) -> Page[UserRead]:
    """A page of users in the caller's tenant."""
    rows = await repository.list_page(session, limit=limit + 1, before=cursor)
    items = [UserRead.model_validate(u) for u in rows[:limit]]
    return Page[UserRead](items=items, next_cursor=items[-1].id if len(rows) > limit else None)


async def create_user(session: AsyncSession, principal: Principal, data: UserCreate) -> UserRead:
    """Create a user in the caller's tenant (tenant comes from the token, never the request)."""
    await ensure_still_admin(session, principal)
    user = User(
        tenant_id=principal.tenant_id,
        email=data.email,
        password_hash=await hash_password_async(data.password.get_secret_value()),
        role=data.role.value,
    )
    repository.add(session, user)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError("A user with this email cannot be created.") from exc
    _audit(session, principal, AuditAction.USER_CREATED, str(user.id))
    await session.commit()
    return UserRead.model_validate(user)


async def update_user(
    session: AsyncSession, principal: Principal, user_id: UUID, data: UserUpdate
) -> UserRead:
    """Change someone's role, or turn their account off or on.

    Turning it off ends their sessions and cancels the API keys they made; the access token they
    hold works until it expires. An admin cannot change their own account, so one always remains.

    Raises:
        NotFoundError: There is no such user in this tenant.
        ConflictError: It is the caller's own account.
        ForbiddenError: The caller is no longer an active admin.
    """
    await ensure_still_admin(session, principal)
    if user_id == principal.user_id:
        raise ConflictError("You cannot change your own account.")
    user = await repository.get(session, user_id)
    if user is None:
        raise NotFoundError
    if data.role is not None and data.role.value != user.role:
        user.role = data.role.value
        _audit(session, principal, AuditAction.USER_ROLE_CHANGED, f"{user.id}:{user.role}")
    if data.is_active is not None and data.is_active != user.is_active:
        user.is_active = data.is_active
        if user.is_active:
            _audit(session, principal, AuditAction.USER_TURNED_ON, str(user.id))
        else:
            _audit(session, principal, AuditAction.USER_TURNED_OFF, str(user.id))
            await auth.revoke_user(session, user.id, utcnow())
            await api_keys.revoke_made_by(session, user.id, utcnow())
    await session.commit()
    return UserRead.model_validate(user)


async def ensure_still_admin(session: AsyncSession, principal: Principal) -> None:
    """Check the database, not only the token: that may be up to 15 minutes behind.

    Also makes admins wait for each other, so two of them cannot turn each other off at once.
    """
    if principal.user_id not in await repository.lock_admins(session):
        raise ForbiddenError


def _audit(session: AsyncSession, principal: Principal, action: AuditAction, target: str) -> None:
    record(
        session,
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        action=action,
        target=f"user:{target}",
    )
