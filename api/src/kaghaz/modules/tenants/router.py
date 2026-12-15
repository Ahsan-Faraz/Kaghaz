"""Tenant routes."""

from typing import Annotated

from fastapi import APIRouter, Depends

from kaghaz.core.principal import Principal
from kaghaz.http.deps import TenantSession, require
from kaghaz.modules.tenants import service
from kaghaz.modules.tenants.schemas import TenantRead
from kaghaz.security.permissions import Permission

router = APIRouter(prefix="/tenants", tags=["tenants"])


@router.get("/me", response_model=TenantRead, summary="Current tenant")
async def get_my_tenant(
    session: TenantSession,
    principal: Annotated[Principal, Depends(require(Permission.TENANT_READ))],
) -> TenantRead:
    """The organisation the caller belongs to."""
    return await service.get_current(session, principal)
