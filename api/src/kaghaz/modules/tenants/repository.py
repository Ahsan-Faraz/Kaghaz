"""Tenant queries."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from kaghaz.db.models import Tenant


async def get(session: AsyncSession, tenant_id: UUID) -> Tenant | None:
    """Tenant by id (RLS: only the session's own tenant is visible)."""
    return await session.get(Tenant, tenant_id)


def add(session: AsyncSession, tenant: Tenant) -> None:
    """Stage a new tenant."""
    session.add(tenant)
