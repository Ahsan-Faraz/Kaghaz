"""User use-cases."""

from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import AuditAction
from kaghaz.core.errors import ConflictError, NotFoundError
from kaghaz.core.pagination import Page
from kaghaz.core.principal import Principal
from kaghaz.db.models import User
from kaghaz.modules.audit.service import record
from kaghaz.modules.users import repository
from kaghaz.modules.users.schemas import UserCreate, UserRead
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
    record(
        session,
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        action=AuditAction.USER_CREATED,
        target=f"user:{user.id}",
    )
    await session.commit()
    return UserRead.model_validate(user)
