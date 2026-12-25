from collections.abc import Callable

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

from kaghaz.security.ratelimit import LOGIN_PER_ACCOUNT

pytestmark = [pytest.mark.integration, pytest.mark.security]


def test_register_login_and_me(client: TestClient, make_account: Callable[..., object]) -> None:
    account = make_account()

    response = client.get("/api/v1/users/me", headers=account.headers)  # type: ignore[attr-defined]

    assert response.status_code == 200
    body = response.json()
    assert body["email"] == account.email  # type: ignore[attr-defined]
    assert body["role"] == "admin"
    assert "password_hash" not in body


def test_wrong_password_is_rejected_and_audited(client: TestClient, make_account) -> None:
    account = make_account()

    bad = client.post(
        "/api/v1/auth/login", json={"email": account.email, "password": "wrong-password-x"}
    )
    audit = client.get("/api/v1/audit", headers=account.headers)

    assert bad.status_code == 401
    assert bad.headers["content-type"] == "application/problem+json"
    assert bad.headers["WWW-Authenticate"] == "Bearer"
    assert "auth.login_failed" in {e["action"] for e in audit.json()["items"]}


def test_unknown_email_gets_the_same_error_as_wrong_password(
    client: TestClient, make_account
) -> None:
    account = make_account()

    wrong_pw = client.post(
        "/api/v1/auth/login", json={"email": account.email, "password": "nope-nope-nope"}
    )
    no_user = client.post(
        "/api/v1/auth/login", json={"email": "ghost@example.com", "password": "nope-nope"}
    )

    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json()["detail"] == no_user.json()["detail"]


def test_refresh_rotates_and_reuse_revokes_the_family(
    make_account, refresh_with: Callable[[str], httpx.Response]
) -> None:
    account = make_account()

    first = refresh_with(account.refresh_token)
    rotated = first.cookies.get("kaghaz_refresh")
    reuse = refresh_with(account.refresh_token)
    after_reuse = refresh_with(rotated)

    assert first.status_code == 200
    assert rotated
    assert rotated != account.refresh_token
    assert reuse.status_code == 401
    assert after_reuse.status_code == 401  # whole family revoked after theft signal


def test_logout_revokes_refresh_token(client: TestClient, make_account, refresh_with) -> None:
    account = make_account()

    client.cookies.clear()
    out = client.post(
        "/api/v1/auth/logout", headers={"Cookie": f"kaghaz_refresh={account.refresh_token}"}
    )
    again = refresh_with(account.refresh_token)

    assert out.status_code == 204
    assert again.status_code == 401


def test_duplicate_email_registration_conflicts(client: TestClient, make_account) -> None:
    account = make_account()

    response = client.post(
        "/api/v1/auth/register",
        json={"tenant_name": "Other Co", "email": account.email, "password": "another-long-pass"},
    )

    assert response.status_code == 409


def test_login_is_rate_limited_per_account(client: TestClient, make_account) -> None:
    account = make_account()  # its successful login already used one hit of the account budget
    remaining = LOGIN_PER_ACCOUNT.max_hits - 1

    codes = [
        client.post(
            "/api/v1/auth/login", json={"email": account.email, "password": "bad-guess-123"}
        ).status_code
        for _ in range(remaining + 1)
    ]

    assert codes[:remaining] == [401] * remaining
    assert codes[remaining] == 429


@pytest.mark.parametrize("password", ["short", "x" * 129])
def test_register_rejects_weak_or_oversized_passwords(client: TestClient, password: str) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={"tenant_name": "Synthetic Co", "email": "pw@example.com", "password": password},
    )

    assert response.status_code == 422


def test_requests_without_token_are_rejected(client: TestClient) -> None:
    response = client.get("/api/v1/users/me")

    assert response.status_code == 401


def test_unsigned_token_is_rejected(client: TestClient, make_account) -> None:
    account = make_account()
    claims = jwt.decode(account.access_token, options={"verify_signature": False})
    forged = jwt.encode(claims | {"role": "admin"}, key=None, algorithm="none")

    response = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {forged}"})

    assert response.status_code == 401


def test_responses_carry_security_headers_and_request_id(client: TestClient) -> None:
    response = client.get("/healthz", headers={"X-Request-ID": "abc12345-test"})

    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Request-ID"] == "abc12345-test"


def test_readyz_reports_dependencies_ok(client: TestClient) -> None:
    assert client.get("/readyz").json() == {"status": "ok"}


def test_a_rejected_request_is_not_repeated_back(client: TestClient) -> None:
    sent = {"email": "someone@example.com", "password": "sample-password-only"}  # no tenant_name

    response = client.post("/api/v1/auth/register", json=sent)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "tenant_name"]
    assert "sample-password-only" not in response.text
