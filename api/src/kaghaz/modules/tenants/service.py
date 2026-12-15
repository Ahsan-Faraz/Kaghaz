"""Tenant use-cases."""

from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.core.errors import NotFoundError
from kaghaz.core.principal import Principal
from kaghaz.modules.tenants import repository
from kaghaz.modules.tenants.schemas import TenantRead


async def get_current(session: AsyncSession, principal: Principal) -> TenantRead:
    """The caller's own tenant."""
    tenant = await repository.get(session, principal.tenant_id)
    if tenant is None:
        raise NotFoundError
    return TenantRead.model_validate(tenant)
