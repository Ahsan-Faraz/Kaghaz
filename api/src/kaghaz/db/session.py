"""Async engine and session factory.

One engine per process (created in the app lifespan / worker init). Sessions are short-lived:
one per request or task. Tenant isolation is applied automatically by kaghaz.db.rls.
"""

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from kaghaz.db import rls


def create_engine(url: str, *, pool_size: int = 10, echo: bool = False) -> AsyncEngine:
    """Create the process-wide async engine."""
    rls.install()
    return create_async_engine(
        url,
        pool_size=pool_size,
        max_overflow=pool_size,
        pool_pre_ping=True,
        pool_recycle=1800,
        echo=echo,
    )


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Session factory. `expire_on_commit=False` so returned objects stay readable after commit."""
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)
