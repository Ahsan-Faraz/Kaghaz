"""Changing roles, turning accounts off, and who the activity log names."""

import asyncio
import uuid
from collections.abc import Callable

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from kaghaz.core.enums import Role
from kaghaz.core.errors import ForbiddenError
from kaghaz.core.principal import Principal
from kaghaz.core.types import TenantId, UserId
from kaghaz.db.models import User
from kaghaz.modules.users import service
from kaghaz.modules.users.schemas import UserUpdate
from tests.integration.api.test_feedback import _create_user
from tests.integration.conftest import Account
from tests.integration.ingest.test_index import _session

pytestmark = [pytest.mark.integration, pytest.mark.security]
USERS, KEYS = "/api/v1/users", "/api/v1/api-keys"
type Login = Callable[[str, str], tuple[str, str]]


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _id(client: TestClient, headers: dict[str, str]) -> str:
    return client.get(f"{USERS}/me", headers=headers).json()["id"]


def test_new_role_counts_from_the_next_token_and_is_logged(
    client: TestClient,
    make_account: Callable[..., Account],
    login_as: Login,
    refresh_with: Callable[[str], httpx.Response],
) -> None:
    admin = make_account()
    email, password = _create_user(client, admin, "viewer")
    access, refresh = login_as(email, password)
    user_id = _id(client, _bearer(access))

    changed = client.patch(f"{USERS}/{user_id}", json={"role": "consultant"}, headers=admin.headers)
    renewed = refresh_with(refresh).json()["access_token"]
    newest = client.get("/api/v1/audit", headers=admin.headers).json()["items"][0]

    assert changed.json()["role"] == "consultant"
    assert client.get(USERS, headers=_bearer(renewed)).status_code == 200  # a viewer gets 403
    assert newest["action"] == "user.role_changed"
    assert newest["target"] == f"user:{user_id}:consultant"
    assert newest["user_email"] == client.get(f"{USERS}/me", headers=admin.headers).json()["email"]


def test_turning_off_ends_sessions_keys_and_admin_power_at_once(
    client: TestClient,
    make_account: Callable[..., Account],
    login_as: Login,
    refresh_with: Callable[[str], httpx.Response],
) -> None:
    owner = make_account()
    email, password = _create_user(client, owner, "admin")
    access, refresh = login_as(email, password)
    old = _bearer(access)
    key = client.post(KEYS, json={"name": "Theirs"}, headers=old).json()["key"]
    kept = client.post(KEYS, json={"name": "Owner's"}, headers=owner.headers).json()["key"]
    url = f"{USERS}/{_id(client, old)}"

    off = client.patch(url, json={"is_active": False}, headers=owner.headers)

    assert off.json()["is_active"] is False
    assert refresh_with(refresh).status_code == 401
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 401
    lookup = "/api/v1/lookup/notices"
    assert client.get(lookup, headers=_bearer(key)).status_code == 401
    assert client.get(lookup, headers=_bearer(kept)).status_code == 403  # works, but law only
    # The access token still lives for some minutes, but opens no way back in:
    back = {"email": f"{uuid.uuid4().hex}@example.com", "password": "long-enough-password"}
    assert client.post(USERS, json=back | {"role": "admin"}, headers=old).status_code == 403
    assert client.post(KEYS, json={"name": "Again"}, headers=old).status_code == 403
    assert client.patch(url, json={"is_active": True}, headers=old).status_code == 403

    assert client.patch(url, json={"is_active": True}, headers=owner.headers).status_code == 200
    assert login_as(email, password)


def test_own_account_other_tenants_and_other_roles_are_refused(
    client: TestClient, make_account: Callable[..., Account], login_as: Login
) -> None:
    admin, stranger = make_account(), make_account()
    access, _ = login_as(*_create_user(client, admin, "consultant"))
    own = f"{USERS}/{admin.user_id}"
    off = {"is_active": False}

    assert client.patch(own, json=off, headers=admin.headers).status_code == 409
    assert client.patch(own, json=off, headers=stranger.headers).status_code == 404
    assert client.patch(own, json=off, headers=_bearer(access)).status_code == 403
    assert client.patch(own, json=off).status_code == 401
    assert client.patch(own, json={}, headers=admin.headers).status_code == 422


async def test_two_admins_cannot_turn_each_other_off_at_once(
    client: TestClient, make_account: Callable[..., Account], login_as: Login
) -> None:
    owner = make_account()
    access, _ = login_as(*_create_user(client, owner, "admin"))
    ids = [uuid.UUID(owner.user_id), uuid.UUID(_id(client, _bearer(access)))]

    async def turn_off(actor: uuid.UUID, target: uuid.UUID) -> None:
        principal = Principal(UserId(actor), TenantId(uuid.UUID(owner.tenant_id)), Role.ADMIN)
        async with _session(owner.tenant_id) as session:
            await service.update_user(session, principal, target, UserUpdate(is_active=False))

    results = await asyncio.gather(turn_off(*ids), turn_off(*reversed(ids)), return_exceptions=True)

    assert sorted(type(r) for r in results if r) == [ForbiddenError]
    async with _session(owner.tenant_id) as session:
        active = (await session.scalars(select(User).where(User.is_active))).all()
    assert len(active) == 1
