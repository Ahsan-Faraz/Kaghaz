"""Shared FastAPI dependencies: resources, sessions (tenant-scoped), principal, permissions."""

from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated, cast

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from kaghaz.core.config import Settings, get_settings
from kaghaz.core.errors import UnauthenticatedError
from kaghaz.core.principal import Principal
from kaghaz.db.rls import bind_tenant
from kaghaz.jobs.queue import JobQueue
from kaghaz.security.permissions import Permission, ensure_permission
from kaghaz.security.ratelimit import RateLimiter
from kaghaz.security.tokens import decode_access_token, jwt_config
from kaghaz.storage.files import FileStore


@dataclass(frozen=True, slots=True)
class Resources:
    """Process-wide resources created once in the lifespan."""

    engine: AsyncEngine
    sessionmaker: async_sessionmaker[AsyncSession]
    redis: Redis
    store: FileStore
    queue: JobQueue


def get_resources(request: Request) -> Resources:
    """Resources attached to the app in the lifespan."""
    return cast("Resources", request.app.state.resources)


SettingsDep = Annotated[Settings, Depends(get_settings)]
ResourcesDep = Annotated[Resources, Depends(get_resources)]

_bearer = HTTPBearer(auto_error=False)


async def get_principal(
    settings: SettingsDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Principal:
    """Authenticate the bearer access token."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthenticatedError
    return decode_access_token(credentials.credentials, jwt_config(settings))


PrincipalDep = Annotated[Principal, Depends(get_principal)]


async def get_public_session(resources: ResourcesDep) -> AsyncIterator[AsyncSession]:
    """Session with no tenant bound: sees no tenant rows. For login/registration flows."""
    async with resources.sessionmaker() as session:
        yield session


async def get_tenant_session(
    resources: ResourcesDep, principal: PrincipalDep
) -> AsyncIterator[AsyncSession]:
    """Session scoped to the caller's tenant; RLS applies to every transaction it opens."""
    async with resources.sessionmaker() as session:
        bind_tenant(session, principal.tenant_id)
        yield session


PublicSession = Annotated[AsyncSession, Depends(get_public_session)]
TenantSession = Annotated[AsyncSession, Depends(get_tenant_session)]


def get_rate_limiter(resources: ResourcesDep) -> RateLimiter:
    """Rate limiter on the shared Redis client."""
    return RateLimiter(resources.redis)


RateLimiterDep = Annotated[RateLimiter, Depends(get_rate_limiter)]


def get_store(resources: ResourcesDep) -> FileStore:
    """Shared file store."""
    return resources.store


def get_job_queue(resources: ResourcesDep) -> JobQueue:
    """Background job producer (overridable in tests)."""
    return resources.queue


StoreDep = Annotated[FileStore, Depends(get_store)]
JobQueueDep = Annotated[JobQueue, Depends(get_job_queue)]


def client_ip(request: Request) -> str:
    """Client address as seen by the app (Uvicorn applies trusted proxy headers)."""
    return request.client.host if request.client else "unknown"


ClientIp = Annotated[str, Depends(client_ip)]


def require(permission: Permission) -> Callable[[Principal], Awaitable[Principal]]:
    """Dependency factory: the caller must hold ``permission``."""

    async def _check(principal: PrincipalDep) -> Principal:
        ensure_permission(principal, permission)
        return principal

    return _check
