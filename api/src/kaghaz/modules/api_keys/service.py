"""API key use-cases."""

from datetime import timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.enums import AuditAction
from kaghaz.core.errors import NotFoundError
from kaghaz.core.pagination import Page
from kaghaz.core.principal import Principal
from kaghaz.db.base import utcnow
from kaghaz.db.models import ApiKey
from kaghaz.modules.api_keys import repository
from kaghaz.modules.api_keys.schemas import ApiKeyCreate, ApiKeyCreated, ApiKeyRead
from kaghaz.modules.audit.service import record
from kaghaz.modules.users.service import ensure_still_admin
from kaghaz.security.api_keys import new_api_key


async def create(session: AsyncSession, principal: Principal, data: ApiKeyCreate) -> ApiKeyCreated:
    """Make a key for the caller's tenant. This is the only time it can be seen."""
    await ensure_still_admin(session, principal)
    raw, digest = new_api_key()
    key = ApiKey(
        tenant_id=principal.tenant_id,
        created_by=principal.user_id,
        name=data.name,
        key_hash=digest,
        reads_notices=data.reads_notices,
        expires_at=utcnow() + timedelta(days=data.expires_in_days),
    )
    repository.add(session, key)
    await session.flush()
    _audit(session, principal, AuditAction.API_KEY_CREATED, key.id)
    await session.commit()
    return ApiKeyCreated(**ApiKeyRead.model_validate(key).model_dump(), key=raw)


async def list_keys(session: AsyncSession, *, limit: int, cursor: UUID | None) -> Page[ApiKeyRead]:
    """The tenant's keys, revoked ones included, newest first."""
    rows = await repository.list_page(session, limit=limit + 1, before=cursor)
    items = [ApiKeyRead.model_validate(k) for k in rows[:limit]]
    return Page[ApiKeyRead](items=items, next_cursor=items[-1].id if len(rows) > limit else None)


async def revoke(session: AsyncSession, principal: Principal, key_id: UUID) -> None:
    """Stop a key at once. Revoking it again changes nothing.

    Raises:
        NotFoundError: There is no such key in this tenant.
    """
    key = await repository.get(session, key_id)
    if key is None:
        raise NotFoundError
    if key.revoked_at is not None:
        return
    key.revoked_at = utcnow()
    _audit(session, principal, AuditAction.API_KEY_REVOKED, key.id)
    await session.commit()


def _audit(session: AsyncSession, principal: Principal, action: AuditAction, key_id: UUID) -> None:
    record(
        session,
        tenant_id=principal.tenant_id,
        user_id=principal.user_id,
        action=action,
        target=f"api_key:{key_id}",
    )
