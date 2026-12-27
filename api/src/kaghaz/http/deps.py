"""Shared FastAPI dependencies: resources, sessions (tenant-scoped), principal, permissions."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from typing import Annotated, cast

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from kaghaz.core.config import Settings, get_settings
from kaghaz.core.errors import UnauthenticatedError, UpstreamUnavailableError
from kaghaz.core.principal import Principal
from kaghaz.core.trace import Sink
from kaghaz.db.rls import bind_tenant
from kaghaz.jobs.queue import JobQueue
from kaghaz.ml.embedder import Embedder
from kaghaz.rag.pipeline import Models
from kaghaz.security.api_keys import KeyHolder, find_holder, note_use
from kaghaz.security.permissions import Permission, ensure_permission
from kaghaz.security.ratelimit import (
    LOOKUPS_PER_KEY,
    WRONG_KEYS_PER_IP,
    RateLimiter,
    key_part,
)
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
    models: Models | None  # None when KAGHAZ_CHAT_ENABLED is false
    answering: asyncio.Semaphore  # one question at a time: the models are not shared
    trace_sink: Sink | None = None  # None: timings go to the log only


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


type TenantSessions = Callable[[], AbstractAsyncContextManager[AsyncSession]]


def get_tenant_sessions(resources: ResourcesDep, principal: PrincipalDep) -> TenantSessions:
    """Opens sessions scoped to the caller's tenant, for work that outlives one transaction."""

    @asynccontextmanager
    async def _open() -> AsyncIterator[AsyncSession]:
        async with resources.sessionmaker() as session:
            bind_tenant(session, principal.tenant_id)
            yield session

    return _open


TenantSessionsDep = Annotated[TenantSessions, Depends(get_tenant_sessions)]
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


def get_models(resources: ResourcesDep) -> Models:
    """Models that answer questions (overridable in tests)."""
    if resources.models is None:
        raise UpstreamUnavailableError
    return resources.models


def get_embedder(resources: ResourcesDep) -> Embedder | None:
    """The search model, or None on a server that runs without models (overridable in tests)."""
    return resources.models.embedder if resources.models else None


EmbedderDep = Annotated[Embedder | None, Depends(get_embedder)]
ModelsDep = Annotated[Models, Depends(get_models)]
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


async def get_key_holder(
    resources: ResourcesDep,
    limiter: RateLimiterDep,
    ip: ClientIp,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> KeyHolder:
    """Authenticate a tenant API key. A user's access token is refused here."""
    if credentials is None:
        raise UnauthenticatedError
    async with resources.sessionmaker() as session:
        holder = await find_holder(session, credentials.credentials)
    if holder is None:
        await limiter.hit("wrong_key", key_part(ip), WRONG_KEYS_PER_IP)
        raise UnauthenticatedError
    await limiter.hit("lookup", str(holder.key_id), LOOKUPS_PER_KEY)
    async with resources.sessionmaker() as session:
        bind_tenant(session, holder.tenant_id)
        await note_use(session, holder)
        await session.commit()
    return holder


KeyHolderDep = Annotated[KeyHolder, Depends(get_key_holder)]


async def get_key_session(
    resources: ResourcesDep, holder: KeyHolderDep
) -> AsyncIterator[AsyncSession]:
    """Session scoped to the tenant of the key; RLS applies as for a user."""
    async with resources.sessionmaker() as session:
        bind_tenant(session, holder.tenant_id)
        yield session


KeySession = Annotated[AsyncSession, Depends(get_key_session)]
