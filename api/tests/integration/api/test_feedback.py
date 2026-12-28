"""From a wrong answer to a test case, with a real database and a scripted model."""

import uuid
from collections.abc import Callable
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update

from kaghaz.db.models import AnswerFeedback, Document
from kaghaz.ingest.versions import apply_versions
from tests.integration.api.test_chat import QUESTION, provider
from tests.integration.api.test_chat import URL as ASK
from tests.integration.conftest import Account
from tests.integration.ingest.test_index import _session
from tests.integration.ingest.test_versions import LAW, _add, editions
from tests.integration.security.test_tenant_isolation import _create_user

pytestmark = [pytest.mark.integration, pytest.mark.security, pytest.mark.usefixtures("provider")]
__all__ = ["editions", "provider"]  # fixtures reused from other tests
URL = "/api/v1/feedback"
RIGHT = {"correct_answer": "Nine percent", "law_quote": "rate nine percent", "tax_year": 2026}
CONFIRM = RIGHT | {"cause": "writing", "no_personal_data": True}


def _ask(client: TestClient, headers: dict[str, str], question: str = QUESTION) -> str:
    response = client.post(ASK, json={"question": question}, headers=headers)
    assert response.status_code == 200, response.text
    return str(response.json()["answer_id"])


@pytest.fixture
def admin(make_account: Callable[..., Account], editions: Any) -> Account:
    return make_account()


@pytest.fixture
def report_url(client: TestClient, admin: Account) -> str:
    """A fresh report by the tenant's admin."""
    body = {"answer_id": _ask(client, admin.headers)}
    created = client.post(URL, json=body, headers=admin.headers)
    assert created.status_code == 201, created.text
    return f"{URL}/{created.json()['id']}"


def test_report_keeps_a_masked_copy_with_its_passages(client: TestClient, admin: Account) -> None:
    answer_id = _ask(client, admin.headers, f"My CNIC is 00000-0000000-0. {QUESTION}")
    body = {"answer_id": answer_id, "comment": "Wrong, call 0300-0000000"}

    created = client.post(URL, json=body, headers=admin.headers)
    again = client.post(URL, json=body, headers=admin.headers)

    assert (created.status_code, again.status_code) == (201, 409)
    saved = client.get(f"{URL}/{created.json()['id']}", headers=admin.headers).json()
    assert saved["question_masked"].startswith("My CNIC is [CNIC_1].")
    assert saved["comment_masked"] == "Wrong, call [PHONE_1]"
    assert saved["answer_masked"] == "The levy rate is nine percent."
    assert any(p["cited"] and "nine percent" in p["text"] for p in saved["passages"])


def test_only_the_person_who_asked_can_report(
    client: TestClient, admin: Account, make_account: Callable[..., Account]
) -> None:
    body = {"answer_id": _ask(client, admin.headers)}

    assert client.post(URL, json=body, headers=make_account().headers).status_code == 404
    assert client.post(URL, json=body).status_code == 401


def test_viewer_can_report_but_not_review(
    client: TestClient, admin: Account, login_as: Callable[[str, str], tuple[str, str]]
) -> None:
    token, _ = login_as(*_create_user(client, admin, "viewer"))
    headers = {"Authorization": f"Bearer {token}"}

    made = client.post(URL, json={"answer_id": _ask(client, headers)}, headers=headers)

    assert made.status_code == 201
    one = f"{URL}/{made.json()['id']}"
    assert client.get(URL, headers=headers).status_code == 403
    assert client.get(one, headers=headers).status_code == 403
    for path, body in (("cause", RIGHT), ("confirm", CONFIRM), ("reject", None)):
        assert client.post(f"{one}/{path}", json=body, headers=headers).status_code == 403
    assert client.post(f"{one}/test-case", headers=headers).status_code == 403


@pytest.mark.parametrize(
    ("quote", "year", "cause"),
    [
        ("rate nine percent", 2026, "writing"),
        ("rate four percent", 2027, "tax_year"),
        ("rate four percent", 2026, "source_data"),
        ("rate twelve percent", 2026, "source_data"),
    ],
)
def test_cause_is_suggested_from_the_stored_law(
    *, client: TestClient, admin: Account, report_url: str, quote: str, year: int, cause: str
) -> None:
    body = {"correct_answer": "x", "law_quote": quote, "tax_year": year}

    found = client.post(f"{report_url}/cause", json=body, headers=admin.headers)

    assert found.status_code == 200, found.text
    assert found.json()["cause"] == cause


def test_confirmed_mistake_becomes_a_test_case_and_leaves_an_audit_trail(
    client: TestClient, admin: Account, report_url: str
) -> None:
    early = client.post(f"{report_url}/test-case", headers=admin.headers)
    confirmed = client.post(f"{report_url}/confirm", json=CONFIRM, headers=admin.headers)
    twice = client.post(f"{report_url}/confirm", json=CONFIRM, headers=admin.headers)
    made = client.post(f"{report_url}/test-case", headers=admin.headers)

    assert (early.status_code, confirmed.status_code, twice.status_code) == (409, 200, 409)
    case = made.json()["case"]
    assert case.pop("id").startswith("report-")
    assert case == {
        "asked_as": "question",
        "question": QUESTION,
        "language": "en",
        "tax_year": 2026,
        "expected_answer": ["Nine percent"],
        "expected_passages": [
            {
                "law": "Synthetic Levy Act, 1990",
                "section": "5",
                "contains": "rate nine percent",
            }
        ],
        "should_refuse": False,
        "tags": ["regression", "writing"],
        "reviewed": False,
    }
    listed = client.get(f"{URL}?status=promoted", headers=admin.headers).json()["items"]
    assert [r["confirmed_cause"] for r in listed] == ["writing"]
    audit = client.get("/api/v1/audit", headers=admin.headers).json()["items"]
    assert {"answer.reported", "answer_report.confirmed", "answer_report.promoted"} <= {
        entry["action"] for entry in audit
    }


@pytest.mark.parametrize(
    "change",
    [
        {"no_personal_data": False},
        {"law_quote": None},
        {"should_refuse": True},
        {"law_quote": "words not in any law"},
    ],
)
def test_incomplete_confirmation_is_refused(
    client: TestClient, admin: Account, report_url: str, change: dict[str, object]
) -> None:
    response = client.post(f"{report_url}/confirm", json=CONFIRM | change, headers=admin.headers)

    assert response.status_code == 422
    assert client.get(report_url, headers=admin.headers).json()["status"] == "new"


def test_rejected_report_makes_no_test(client: TestClient, admin: Account, report_url: str) -> None:
    rejected = client.post(f"{report_url}/reject", headers=admin.headers)

    assert rejected.json()["status"] == "rejected"
    assert client.post(f"{report_url}/test-case", headers=admin.headers).status_code == 409


async def test_words_printed_twice_point_to_the_passage_the_model_was_given(
    client: TestClient, admin: Account, report_url: str
) -> None:
    async with _session(None) as session:
        other = await _add(
            session,
            "Another Synthetic Act",
            [({"section": "9"}, "foreign rate nine percent")],
            starts=date(2025, 7, 1),
        )
        await apply_versions(session)
    try:
        found = client.post(f"{report_url}/cause", json=RIGHT, headers=admin.headers).json()
    finally:
        async with _session(None) as session:
            await session.execute(delete(Document).where(Document.id == other))
            await session.commit()

    assert len(found["found_in"]) == 1
    assert found["found_in"][0].startswith(LAW)


async def test_another_tenant_cannot_see_or_change_a_report(
    client: TestClient,
    admin: Account,
    report_url: str,
    make_account: Callable[..., Account],
) -> None:
    stranger, report_id = make_account(), uuid.UUID(report_url.rpartition("/")[2])

    assert client.get(URL, headers=stranger.headers).json()["items"] == []
    assert client.get(report_url, headers=stranger.headers).status_code == 404
    assert client.post(f"{report_url}/reject", headers=stranger.headers).status_code == 404
    for tenant, visible in ((stranger.tenant_id, 0), (admin.tenant_id, 1)):
        async with _session(tenant) as session:
            rows = select(func.count()).where(AnswerFeedback.id == report_id)
            assert await session.scalar(rows) == visible
            touched = await session.execute(
                update(AnswerFeedback)
                .where(AnswerFeedback.id == report_id)
                .values(comment_masked="x")
            )
            assert touched.rowcount == visible
            await session.rollback()
