"""API keys, the lookup endpoints behind them, and the MCP server on top."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from mcp import Client
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from kaghaz.agent.tools import LAW_TITLES
from kaghaz.db.models import ApiKey, AuditLog
from kaghaz.llm.providers.fake import FakeProvider
from kaghaz.security.ratelimit import LOOKUPS_PER_KEY, WRONG_KEYS_PER_IP
from kaghaz_mcp.client import KaghazClient
from kaghaz_mcp.config import McpSettings
from kaghaz_mcp.server import create_server
from tests.integration.api.test_agent import _notice
from tests.integration.api.test_chat import provider
from tests.integration.api.test_feedback import _create_user
from tests.integration.api.test_notices import SECRETS
from tests.integration.conftest import Account
from tests.integration.ingest.test_index import _session
from tests.integration.ingest.test_versions import LAW, editions

pytestmark = [pytest.mark.integration, pytest.mark.security]
__all__ = ["editions", "provider"]
KEYS, LOOKUP = "/api/v1/api-keys", "/api/v1/lookup"
SEARCH = {"query": "levy rate section 5", "tax_year": 2026}


def _key(client: TestClient, account: Account, *, notices: bool = False) -> tuple[str, dict]:
    body = {"name": "Claude", "reads_notices": notices}
    made = client.post(KEYS, json=body, headers=account.headers)
    assert made.status_code == 201, made.text
    assert made.headers["cache-control"] == "no-store"
    return made.json()["id"], {"Authorization": f"Bearer {made.json()['key']}"}


async def test_key_is_shown_once_stored_as_a_hash_and_audited(
    client: TestClient, make_account: Callable[..., Account]
) -> None:
    account = make_account()
    key_id, headers = _key(client, account)
    raw = headers["Authorization"].removeprefix("Bearer ")

    listed = client.get(KEYS, headers=account.headers)
    client.delete(f"{KEYS}/{key_id}", headers=account.headers)
    async with _session(account.tenant_id) as session:
        stored = (await session.scalars(select(ApiKey))).one()
        actions = (await session.scalars(select(AuditLog.action))).all()

    assert raw not in listed.text
    assert "hash" not in listed.text
    assert len(stored.key_hash) == 32
    assert raw.encode() not in stored.key_hash
    assert {"api_key.created", "api_key.revoked"} <= set(actions)


def test_only_an_admin_manages_keys(
    client: TestClient,
    make_account: Callable[..., Account],
    login_as: Callable[[str, str], tuple[str, str]],
) -> None:
    admin = make_account()
    key_id, _ = _key(client, admin)
    for role in ("consultant", "viewer"):
        token, _ = login_as(*_create_user(client, admin, role))
        headers = {"Authorization": f"Bearer {token}"}
        assert client.post(KEYS, json={"name": "x"}, headers=headers).status_code == 403
        assert client.get(KEYS, headers=headers).status_code == 403
        assert client.delete(f"{KEYS}/{key_id}", headers=headers).status_code == 403


def test_another_tenant_cannot_see_or_revoke_a_key(
    client: TestClient, make_account: Callable[..., Account]
) -> None:
    owner, other = make_account("Tenant A"), make_account("Tenant B")
    key_id, headers = _key(client, owner, notices=True)

    assert client.get(KEYS, headers=other.headers).json()["items"] == []
    assert client.delete(f"{KEYS}/{key_id}", headers=other.headers).status_code == 404
    assert client.get(f"{LOOKUP}/notices", headers=headers).status_code == 200


async def test_database_refuses_other_tenants_and_changes_to_a_key(
    client: TestClient, make_account: Callable[..., Account]
) -> None:
    owner, other = make_account("Tenant A"), make_account("Tenant B")
    key_id, _ = _key(client, owner)
    async with _session(other.tenant_id) as session:
        assert (await session.scalars(select(ApiKey))).all() == []
        changed = await session.execute(
            update(ApiKey).where(ApiKey.id == uuid.UUID(key_id)).values(revoked_at=None)
        )
        assert changed.rowcount == 0
    for change in (
        "UPDATE api_keys SET reads_notices = true",
        "UPDATE api_keys SET expires_at = now() + interval '9 years'",
        "DELETE FROM api_keys",
    ):
        async with _session(owner.tenant_id) as session:
            with pytest.raises(DBAPIError, match="permission denied"):
                await session.execute(text(change))


async def test_revoked_expired_and_unknown_keys_are_refused(
    client: TestClient, stack, make_account: Callable[..., Account]
) -> None:
    account = make_account()
    revoked_id, revoked = _key(client, account, notices=True)
    expired_id, expired = _key(client, account, notices=True)
    url = f"{LOOKUP}/notices"
    assert client.get(url, headers=revoked).status_code == 200
    assert client.get(url, headers=expired).status_code == 200

    assert client.delete(f"{KEYS}/{revoked_id}", headers=account.headers).status_code == 204
    from sqlalchemy.ext.asyncio import create_async_engine

    engine = create_async_engine(stack.url("postgres", "postgres"))
    async with engine.begin() as connection:
        await connection.execute(
            update(ApiKey)
            .where(ApiKey.id == uuid.UUID(expired_id))
            .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    await engine.dispose()

    unknown = {"Authorization": "Bearer kaghaz_unknown"}
    for headers in (revoked, expired, unknown, {}):
        assert client.get(url, headers=headers).status_code == 401


def test_key_opens_nothing_else_and_a_login_does_not_open_the_lookup(
    client: TestClient, make_account: Callable[..., Account]
) -> None:
    account = make_account()
    _, headers = _key(client, account, notices=True)

    for method, url in (
        ("GET", "/api/v1/users/me"),
        ("GET", "/api/v1/notices"),
        ("GET", "/api/v1/documents"),
        ("GET", "/api/v1/audit-log"),
        ("GET", KEYS),
        ("POST", KEYS),
        ("POST", "/api/v1/agent/runs"),
        ("POST", "/api/v1/chat/answers"),
    ):
        assert client.request(method, url, headers=headers).status_code in {401, 404}, url
    assert client.get("/api/v1/users/me", headers=headers).status_code == 401
    assert client.get(f"{LOOKUP}/notices", headers=account.headers).status_code == 401


def test_law_is_read_in_the_edition_of_the_year(
    client: TestClient,
    provider: FakeProvider,
    make_account: Callable[..., Account],
    editions,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(LAW_TITLES, "sales_tax", LAW)
    _, headers = _key(client, make_account())
    url = f"{LOOKUP}/laws/sales_tax/sections/5"

    old = client.get(url, params={"tax_year": 2026}, headers=headers).json()
    new = client.get(url, params={"tax_year": 2027}, headers=headers).json()
    none = client.get(url, params={"tax_year": 2010}, headers=headers).json()
    searched = client.post(f"{LOOKUP}/law-searches", json=SEARCH, headers=headers).json()

    assert "nine percent" in old["passages"][0]["text"]
    assert old["passages"][0]["later_amendments"] == ["Finance Act, 2026 (from tax year 2027)"]
    assert "four percent" in new["passages"][0]["text"]
    assert none["passages"] == []
    assert "nine percent" in searched["passages"][0]["text"]
    assert (searched["tax_year"], searched["tax_year_assumed"]) == (2026, False)
    assert provider.requests == []  # no text is written by a model


def test_struck_down_section_comes_with_the_warning(
    client: TestClient, make_account: Callable[..., Account]
) -> None:
    _, headers = _key(client, make_account())

    income = client.get(f"{LOOKUP}/laws/income_tax/sections/7E", headers=headers).json()
    sales = client.get(f"{LOOKUP}/laws/sales_tax/sections/7E", headers=headers).json()

    assert "struck down section 7E" in income["court_rulings"][0]["text"]
    assert income["tax_year_assumed"]
    assert sales["court_rulings"] == []


async def test_notices_need_a_key_that_may_read_them_and_stay_masked(
    client: TestClient, make_account: Callable[..., Account]
) -> None:
    owner, other = make_account("Tenant A"), make_account("Tenant B")
    notice_id = await _notice(client, owner)
    url = f"{LOOKUP}/notices/{notice_id}"
    _, law_only = _key(client, owner)
    key_id, allowed = _key(client, owner, notices=True)
    _, foreign = _key(client, other, notices=True)

    assert client.get(url, headers=law_only).status_code == 403
    assert client.get(f"{LOOKUP}/notices", headers=law_only).status_code == 403
    assert client.get(url, headers=foreign).status_code == 404
    assert client.get(f"{LOOKUP}/notices", headers=foreign).json()["items"] == []

    listed = client.get(f"{LOOKUP}/notices", headers=allowed)
    read = client.get(url, headers=allowed)
    assert [n["id"] for n in listed.json()["items"]] == [notice_id]
    assert "[NAME_1]" in read.text
    assert not any(secret in listed.text + read.text for secret in SECRETS)
    async with _session(owner.tenant_id) as session:
        entries = await session.scalars(
            select(AuditLog.target).where(AuditLog.action == "notice.read_by_key")
        )
        used = (await session.get(ApiKey, uuid.UUID(key_id))).last_used_at
    assert entries.all() == [f"notice:{notice_id} api_key:{key_id}"]
    assert used is not None


def test_lookups_and_wrong_keys_are_limited(
    client: TestClient, make_account: Callable[..., Account]
) -> None:
    _, headers = _key(client, make_account(), notices=True)
    url = f"{LOOKUP}/notices"

    good = [client.get(url, headers=headers).status_code for _ in range(LOOKUPS_PER_KEY.max_hits)]
    assert set(good) == {200}
    assert client.get(url, headers=headers).status_code == 429

    wrong = {"Authorization": "Bearer kaghaz_wrong"}
    bad = [client.get(url, headers=wrong).status_code for _ in range(WRONG_KEYS_PER_IP.max_hits)]
    assert set(bad) == {401}
    assert client.get(url, headers=wrong).status_code == 429


class _App(httpx.AsyncBaseTransport):
    """Sends the MCP server's requests to the real app."""

    def __init__(self, client: TestClient) -> None:
        self._client = client

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        sent = self._client.request(
            request.method, str(request.url), headers=dict(request.headers), content=request.content
        )
        return httpx.Response(sent.status_code, content=sent.content, headers={"x": "y"})


async def test_mcp_server_understands_the_real_api(
    client: TestClient, provider: FakeProvider, make_account: Callable[..., Account], editions
) -> None:
    account = make_account()
    notice_id = await _notice(client, account)
    _, headers = _key(client, account, notices=True)
    settings = McpSettings(
        api_key=headers["Authorization"].removeprefix("Bearer "), api_base_url="http://127.0.0.1"
    )
    server = create_server(KaghazClient(settings, transport=_App(client)))

    async with Client(server) as mcp:
        calls = {
            "search": await mcp.call_tool("search_law", SEARCH),
            "section": await mcp.call_tool("get_section", {"law": "customs", "section": "7E"}),
            "list": await mcp.call_tool("explain_notice", {}),
            "notice": await mcp.call_tool("explain_notice", {"notice_id": notice_id}),
        }

    said = {name: result.content[0].text for name, result in calls.items()}
    assert not any(result.is_error for result in calls.values()), said
    assert "nine percent" in said["search"]
    assert "Section 7E is not stored" in said["section"]
    assert notice_id in said["list"]
    assert "Sections named: 138(1)" in said["notice"]
    assert not any(secret in said["notice"] for secret in SECRETS)
