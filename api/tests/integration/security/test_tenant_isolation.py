"""Tenant isolation, tested at both the API and the database (RLS) level."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from kaghaz.core.config import get_settings
from kaghaz.db.rls import bind_tenant
from kaghaz.db.session import create_engine, create_sessionmaker

pytestmark = [pytest.mark.integration, pytest.mark.security]


def _create_user(client: TestClient, admin, role: str) -> tuple[str, str]:
    email, password = f"{role}-{uuid.uuid4().hex[:8]}@example.com", "long-enough-password"
    response = client.post(
        "/api/v1/users",
        headers=admin.headers,
        json={"email": email, "password": password, "role": role},
    )
    assert response.status_code == 201, response.text
    return email, password


def test_admin_sees_only_own_tenant_users(client: TestClient, make_account) -> None:
    tenant_a, tenant_b = make_account("Tenant A"), make_account("Tenant B")

    listed = client.get("/api/v1/users", headers=tenant_a.headers).json()["items"]

    assert {u["tenant_id"] for u in listed} == {tenant_a.tenant_id}
    assert tenant_b.user_id not in {u["id"] for u in listed}


def test_created_user_lands_in_callers_tenant_only(client: TestClient, make_account) -> None:
    tenant_a = make_account("Tenant A")

    response = client.post(
        "/api/v1/users",
        headers=tenant_a.headers,
        json={
            "email": "x@example.com",
            "password": "long-enough-pass",
            "role": "viewer",
            "tenant_id": str(uuid.uuid4()),
        },
    )

    assert response.status_code == 422  # extra fields forbidden: tenant always comes from the token


@pytest.mark.parametrize(
    ("role", "can_list", "can_create", "can_audit"),
    [("viewer", False, False, False), ("consultant", True, False, False)],
)
def test_role_permissions_are_enforced(
    *,
    client: TestClient,
    make_account,
    login_as,
    role: str,
    can_list: bool,
    can_create: bool,
    can_audit: bool,
) -> None:
    admin = make_account()
    email, password = _create_user(client, admin, role)
    access, _ = login_as(email, password)
    headers = {"Authorization": f"Bearer {access}"}

    listed = client.get("/api/v1/users", headers=headers)
    created = client.post(
        "/api/v1/users",
        headers=headers,
        json={"email": f"n-{uuid.uuid4().hex[:6]}@example.com", "password": "long-enough-pass"},
    )
    audit = client.get("/api/v1/audit", headers=headers)

    assert (listed.status_code == 200) is can_list
    assert (created.status_code == 201) is can_create
    assert (audit.status_code == 200) is can_audit


async def test_rls_blocks_cross_tenant_reads_and_writes(make_account) -> None:
    tenant_a, tenant_b = make_account("Tenant A"), make_account("Tenant B")
    engine = create_engine(str(get_settings().database_url), pool_size=1)
    sessions = create_sessionmaker(engine)
    try:
        async with sessions() as anonymous:
            visible = (await anonymous.execute(text("SELECT count(*) FROM users"))).scalar_one()
            assert visible == 0  # no tenant bound -> fail closed

        async with sessions() as session:
            bind_tenant(session, uuid.UUID(tenant_a.tenant_id))
            tenants = (
                (await session.execute(text("SELECT DISTINCT tenant_id FROM users")))
                .scalars()
                .all()
            )
            assert [str(t) for t in tenants] == [tenant_a.tenant_id]

            updated = await session.execute(
                text("UPDATE users SET is_active = false WHERE id = :id"), {"id": tenant_b.user_id}
            )
            assert updated.rowcount == 0  # type: ignore[attr-defined]

            with pytest.raises(DBAPIError, match="row-level security"):
                await session.execute(
                    text("INSERT INTO audit_log (id, tenant_id, action) VALUES (:id, :tid, 'x')"),
                    {"id": uuid.uuid4(), "tid": tenant_b.tenant_id},
                )
    finally:
        await engine.dispose()


async def test_audit_log_is_append_only_for_app_role(make_account) -> None:
    tenant_a = make_account()
    engine = create_engine(str(get_settings().database_url), pool_size=1)
    try:
        for statement in ("UPDATE audit_log SET action = 'tampered'", "DELETE FROM audit_log"):
            async with create_sessionmaker(engine)() as session:
                bind_tenant(session, uuid.UUID(tenant_a.tenant_id))
                with pytest.raises(DBAPIError, match="permission denied"):
                    await session.execute(text(statement))
    finally:
        await engine.dispose()


async def test_tenant_cannot_create_public_rows(make_account) -> None:
    tenant_a = make_account()
    engine = create_engine(str(get_settings().database_url), pool_size=1)
    try:
        async with create_sessionmaker(engine)() as session:
            bind_tenant(session, uuid.UUID(tenant_a.tenant_id))
            with pytest.raises(DBAPIError):
                await session.execute(
                    text("INSERT INTO audit_log (id, tenant_id, action) VALUES (:id, NULL, 'x')"),
                    {"id": uuid.uuid4()},
                )
    finally:
        await engine.dispose()
