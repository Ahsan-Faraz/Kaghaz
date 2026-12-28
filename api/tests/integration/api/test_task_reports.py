"""A wrong answer of a task: reported, reviewed, and made into a test unless it needs a notice."""

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from kaghaz.db.models import AnswerFeedback
from tests.integration.api.test_agent import CNIC, DRAFT, READ, Script, _events, _notice, play
from tests.integration.api.test_agent import URL as RUNS
from tests.integration.api.test_feedback import CONFIRM, RIGHT, _create_user
from tests.integration.api.test_feedback import URL as REPORTS
from tests.integration.api.test_notices import SECRETS
from tests.integration.conftest import Account
from tests.integration.ingest.test_index import _session
from tests.integration.ingest.test_versions import editions

pytestmark = [pytest.mark.integration, pytest.mark.security]
__all__ = ["editions", "play"]
SEARCH = {"tool": "search_law", "query": "levy rate under section 5", "tax_year": 2026}
QUESTION = "What is the levy rate under section 5 in tax year 2026?"


def _run(client: TestClient, account: Account, question: str, notice_id: str | None = None) -> dict:
    ask = {"question": question, "notice_id": notice_id}
    return _events(client.post(RUNS, json=ask, headers=account.headers))[-1][1]


def _report(client: TestClient, account: Account, run: dict) -> str:
    body = {"run_id": run["id"], "comment": "Wrong"}
    made = client.post(REPORTS, json=body, headers=account.headers)
    assert made.status_code == 201, made.text
    again = client.post(REPORTS, json=body, headers=account.headers)
    assert again.status_code == 409
    return f"{REPORTS}/{made.json()['id']}"


def test_wrong_law_task_becomes_a_test_that_is_asked_as_a_task(
    client: TestClient, play: Callable[..., Script], make_account: Callable[..., Account], editions
) -> None:
    account = make_account()
    play(SEARCH)
    url = _report(client, account, _run(client, account, f"{QUESTION} My CNIC is {CNIC}."))

    seen = client.get(url, headers=account.headers).json()
    cause = client.post(f"{url}/cause", json=RIGHT, headers=account.headers).json()
    client.post(f"{url}/confirm", json=CONFIRM, headers=account.headers)
    case = client.post(f"{url}/test-case", headers=account.headers).json()["case"]

    assert CNIC not in repr(seen)
    assert [(s["tool"], s["outcome"]) for s in seen["steps"]] == [("search_law", "done")]
    assert any("nine percent" in p["text"] and p["page"] for p in seen["passages"])
    assert cause["cause"] == "writing"
    assert case["asked_as"] == "task"
    assert case["expected_passages"][0]["contains"] == "rate nine percent"


async def test_report_about_a_notice_keeps_it_private_and_makes_no_test(
    client: TestClient, play: Callable[..., Script], make_account: Callable[..., Account]
) -> None:
    account = make_account()
    play(READ)
    notice_id = await _notice(client, account)
    url = _report(client, account, _run(client, account, "What must I pay?", notice_id))

    seen = client.get(url, headers=account.headers).json()
    proof = {"correct_answer": "Rs 250,000", "tax_year": 2026}
    found = [
        client.post(
            f"{url}/cause", json=proof | {"law_quote": quote}, headers=account.headers
        ).json()
        for quote in ("Amount demanded: Rs 250,000", "words printed nowhere")
    ]
    confirm = proof | {
        "law_quote": "Amount demanded: Rs 250,000",
        "cause": "writing",
        "no_personal_data": True,
    }
    confirmed = client.post(f"{url}/confirm", json=confirm, headers=account.headers)

    assert seen["notice_id"] == notice_id
    assert seen["passages"] == []  # the notice is not copied into the report
    assert [f["cause"] for f in found] == ["writing", "source_data"]
    assert found[0]["found_in"] == ["The notice"]
    assert confirmed.json()["status"] == "confirmed"
    assert client.post(f"{url}/test-case", headers=account.headers).status_code == 409
    async with _session(account.tenant_id) as session:
        row = (await session.scalars(select(AnswerFeedback))).one()
        stored = repr({c.name: getattr(row, c.name) for c in AnswerFeedback.__table__.columns})
    assert "[NAME_1]" in stored
    assert not any(secret in stored for secret in SECRETS)


async def test_only_the_owner_reports_a_task_and_only_once_it_is_done(
    client: TestClient,
    play: Callable[..., Script],
    make_account: Callable[..., Account],
    login_as: Callable[[str, str], tuple[str, str]],
) -> None:
    owner = make_account()
    play(READ, DRAFT)
    waiting = _run(client, owner, "Reply to it", await _notice(client, owner))
    token, _ = login_as(*_create_user(client, owner, "admin"))
    body = {"run_id": waiting["id"]}

    assert waiting["status"] == "waiting"
    assert client.post(REPORTS, json=body, headers=owner.headers).status_code == 409
    for headers in ({"Authorization": f"Bearer {token}"}, make_account().headers):
        assert client.post(REPORTS, json=body, headers=headers).status_code == 404
    both = body | {"answer_id": waiting["id"]}
    for wrong in (both, {}):
        assert client.post(REPORTS, json=wrong, headers=owner.headers).status_code == 422
