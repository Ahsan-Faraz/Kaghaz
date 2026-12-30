"""Real Postgres (pgvector) + Redis via testcontainers, migrated with Alembic as kaghaz_owner.

The app connects as kaghaz_app, exactly like production, so RLS is really exercised.
"""

import asyncio
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import asyncpg
import httpx
import pytest
import redis
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from testcontainers.community.postgres import PostgresContainer
from testcontainers.community.redis import RedisContainer

from kaghaz.core.config import get_settings
from kaghaz.http.deps import get_job_queue
from kaghaz.main import create_app

API_DIR = Path(__file__).resolve().parents[2]
ROLES_SQL = API_DIR.parent / "infra" / "postgres" / "sql" / "roles.sql"
PASSWORDS = {"owner_pw": "owner-test-pw", "app_pw": "app-test-pw", "ingest_pw": "ingest-test-pw"}


@dataclass(frozen=True)
class Stack:
    """Connection details of the running test stack."""

    host: str
    port: int
    redis_url: str

    def url(self, role: str, password: str, driver: str = "postgresql+asyncpg") -> str:
        """DSN for a role."""
        return f"{driver}://{role}:{password}@{self.host}:{self.port}/kaghaz"


def _roles_script() -> str:
    script = ROLES_SQL.read_text(encoding="utf-8")
    for name, value in PASSWORDS.items():
        script = script.replace(f":'{name}'", f"'{value}'")
    return script


async def _bootstrap(superuser_dsn: str) -> None:
    conn = await asyncpg.connect(superuser_dsn)
    try:
        await conn.execute(_roles_script())
    finally:
        await conn.close()


@contextmanager
def running_stack(env: pytest.MonkeyPatch, storage_dir: str) -> Iterator[Stack]:
    """Start containers, create roles, run migrations, point settings at them."""
    with (
        PostgresContainer(
            "pgvector/pgvector:1.0.0-pg18",
            username="postgres",
            password="postgres",
            dbname="kaghaz",
        ) as pg,
        RedisContainer("redis:8.12-trixie") as rd,
    ):
        host = pg.get_container_host_ip()
        port = int(pg.get_exposed_port(5432))
        s = Stack(
            host=host,
            port=port,
            redis_url=f"redis://{rd.get_container_host_ip()}:{rd.get_exposed_port(6379)}/0",
        )
        asyncio.run(_bootstrap(s.url("postgres", "postgres", driver="postgresql")))

        env.setenv("KAGHAZ_DATABASE_URL", s.url("kaghaz_owner", PASSWORDS["owner_pw"]))
        command.upgrade(Config(str(API_DIR / "alembic.ini")), "head")

        env.setenv("KAGHAZ_DATABASE_URL", s.url("kaghaz_app", PASSWORDS["app_pw"]))
        env.setenv("KAGHAZ_REDIS_URL", s.redis_url)
        env.setenv("KAGHAZ_INGEST_DATABASE_URL", s.url("kaghaz_ingest", PASSWORDS["ingest_pw"]))
        env.setenv("KAGHAZ_STORAGE_DIR", storage_dir)
        env.setenv("KAGHAZ_LAYOUT_ENGINE", "none")
        get_settings.cache_clear()
        yield s


@pytest.fixture(scope="session")
def stack(
    base_env: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Stack]:
    """The databases of the whole test session."""
    with running_stack(base_env, str(tmp_path_factory.mktemp("storage"))) as s:
        yield s


class RecordingQueue:
    """Test double for the job queue: records what would be sent to the worker."""

    def __init__(self) -> None:
        """Start empty."""
        self.ingest_calls: list[tuple[uuid.UUID, uuid.UUID | None]] = []
        self.notice_calls: list[tuple[uuid.UUID, uuid.UUID]] = []
        self.index_calls: list[tuple[uuid.UUID, uuid.UUID | None]] = []

    async def enqueue_ingest(self, document_id: uuid.UUID, tenant_id: uuid.UUID | None) -> None:
        """Record instead of sending."""
        self.ingest_calls.append((document_id, tenant_id))

    async def enqueue_notice(self, document_id: uuid.UUID, tenant_id: uuid.UUID) -> None:
        """Record instead of sending."""
        self.notice_calls.append((document_id, tenant_id))

    async def enqueue_index(self, document_id: uuid.UUID, tenant_id: uuid.UUID | None) -> None:
        """Record instead of sending."""
        self.index_calls.append((document_id, tenant_id))


@pytest.fixture
def queue() -> RecordingQueue:
    """The recording job queue used by ``client``."""
    return RecordingQueue()


@pytest.fixture
def client(stack: Stack, queue: RecordingQueue) -> Iterator[TestClient]:
    """App client with a clean rate-limit state and a recording job queue."""
    redis.Redis.from_url(stack.redis_url).flushdb()
    app = create_app()
    app.dependency_overrides[get_job_queue] = lambda: queue
    with TestClient(app) as test_client:
        yield test_client


@dataclass(frozen=True)
class Account:
    """A registered admin and their tokens."""

    email: str
    password: str
    access_token: str
    refresh_token: str
    user_id: str
    tenant_id: str

    @property
    def headers(self) -> dict[str, str]:
        """Authorization header."""
        return {"Authorization": f"Bearer {self.access_token}"}


def unique_email(prefix: str = "user") -> str:
    """Synthetic, collision-free email on a reserved test domain."""
    return f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"


def login(client: TestClient, email: str, password: str) -> tuple[str, str]:
    """Return (access_token, refresh_token)."""
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    refresh = response.cookies.get("kaghaz_refresh")
    assert refresh
    client.cookies.clear()
    return response.json()["access_token"], refresh


def register(client: TestClient, tenant_name: str = "Synthetic Tax Co") -> Account:
    """Register a tenant + admin and log in."""
    email, password = unique_email("admin"), "correct-horse-battery"
    response = client.post(
        "/api/v1/auth/register",
        json={"tenant_name": tenant_name, "email": email, "password": password},
    )
    assert response.status_code == 201, response.text
    user = response.json()["user"]
    access, refresh = login(client, email, password)
    return Account(email, password, access, refresh, user["id"], user["tenant_id"])


def post_refresh(client: TestClient, refresh_token: str) -> httpx.Response:
    """Call /auth/refresh with an explicit cookie (the jar is cleared to avoid ambiguity)."""
    client.cookies.clear()
    response = client.post(
        "/api/v1/auth/refresh", headers={"Cookie": f"kaghaz_refresh={refresh_token}"}
    )
    client.cookies.clear()
    return response


@pytest.fixture
def make_account(client: TestClient) -> Callable[..., Account]:
    """Factory: register a fresh tenant + admin and log in."""
    return lambda tenant_name="Synthetic Tax Co": register(client, tenant_name)


@pytest.fixture
def refresh_with(client: TestClient) -> Callable[[str], httpx.Response]:
    """Factory: call /auth/refresh with a given refresh token."""
    return lambda token: post_refresh(client, token)


@pytest.fixture
def login_as(client: TestClient) -> Callable[[str, str], tuple[str, str]]:
    """Factory: log in and return (access_token, refresh_token)."""
    return lambda email, password: login(client, email, password)
