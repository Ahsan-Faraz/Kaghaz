"""Agent runs over HTTP: approval, saved state, records and tenant isolation."""

import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from kaghaz.core.errors import UpstreamUnavailableError
from kaghaz.db.models import AgentCheckpoint, AgentRun, AuditLog, ToolCall
from kaghaz.http.deps import get_models
from kaghaz.llm.adapter import LLM, LLMRequest
from kaghaz.llm.providers.fake import FakeProvider
from kaghaz.rag.pipeline import Models
from tests.integration.api.test_chat import WordOverlap
from tests.integration.api.test_feedback import _create_user
from tests.integration.api.test_notices import SECRETS, _process, _reply, _upload
from tests.integration.conftest import Account
from tests.integration.ingest.test_index import HashingEmbedder, _session
from tests.integration.ingest.test_versions import editions

pytestmark = [pytest.mark.integration, pytest.mark.security]
__all__ = ["editions"]
URL = "/api/v1/agent/runs"
CNIC = "11111-1111111-1"


class Script(FakeProvider):
    """Plays a fixed list of decisions, then finishes."""

    def __init__(self, *actions: dict) -> None:
        super().__init__(self._answer)
        self.actions = list(actions)
        self.broken = False

    def _answer(self, request: LLMRequest) -> str:
        wanted = request.schema["properties"]
        if "action" in wanted:
            if self.broken:
                raise UpstreamUnavailableError
            return json.dumps(
                {
                    "reply_wanted": False,
                    "still_needed": "",
                    "action": self.actions.pop(0) if self.actions else {"tool": "finish"},
                }
            )
        if "verdicts" in wanted:
            return _reply(request)
        claim = {"text": "[NAME_1] must pay Rs. 250,000 for tax year 2024.", "citations": [1]}
        return json.dumps(
            {"claims": [claim], "insufficient_evidence": False, "clarifying_question": None}
        )


READ, DRAFT = {"tool": "extract_notice"}, {"tool": "draft_reply"}


@pytest.fixture
def play(client: TestClient) -> Callable[..., Script]:
    """Put a script behind the endpoint."""

    def _play(*actions: dict) -> Script:
        script = Script(*actions)
        models = Models(HashingEmbedder(), WordOverlap(), LLM(script, timeout_seconds=5))
        client.app.dependency_overrides[get_models] = lambda: models
        return script

    return _play


def _events(response) -> list[tuple[str, dict]]:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    parts = [block.split("\n", 1) for block in response.text.strip().split("\n\n")]
    return [
        (name.removeprefix("event: "), json.loads(data.removeprefix("data: ")))
        for name, data in parts
    ]


def _list(client: TestClient, headers: dict[str, str]) -> list[dict]:
    return client.get(URL, headers=headers).json()["items"]


async def _notice(client: TestClient, account: Account) -> str:
    document_id = _upload(client, account)
    await _process(document_id, account.tenant_id, FakeProvider(_reply))
    listed = client.get("/api/v1/notices", headers=account.headers).json()["items"]
    return next(n["id"] for n in listed if n["document_id"] == document_id)


async def test_run_waits_for_approval_then_drafts_and_answers(
    client: TestClient, play: Callable[..., Script], make_account: Callable[..., Account]
) -> None:
    account, script = make_account(), play(READ, DRAFT)
    ask = {
        "question": f"What must I pay? Draft a reply. My CNIC is {CNIC}.",
        "notice_id": await _notice(client, account),
    }

    first = _events(client.post(URL, json=ask, headers=account.headers))
    run = first[-1][1]
    assert [name for name, _ in first] == ["started", "step", "run"]
    assert (run["status"], run["waiting_for"]) == ("waiting", "draft_reply")
    assert run["answer"] is run["draft_reply"] is None

    url = f"{URL}/{run['id']}/approval"
    yes = {"tool": "draft_reply", "approved": True}
    done = _events(client.post(url, json=yes, headers=account.headers))[-1][1]
    assert done["status"] == "done"
    assert [(s["tool"], s["outcome"]) for s in done["steps"]] == [
        ("extract_notice", "done"),
        ("draft_reply", "done"),
    ]
    assert done["draft_reply"]["text"].startswith("DRAFT")
    assert done["answer"]["claims"][0]["text"].startswith("Testa Personova must pay")
    assert [s["kind"] for s in done["answer"]["sources"]] == ["notice"]
    assert client.get(f"{URL}/{run['id']}", headers=account.headers).json() == done
    assert client.post(url, json=yes, headers=account.headers).status_code == 409

    seen = "".join(r.user for r in script.requests)
    assert not any(secret in seen for secret in (*SECRETS, CNIC))
    async with _session(account.tenant_id) as session:
        stored = (await session.scalars(select(AgentRun))).one()
        calls = (await session.scalars(select(ToolCall).order_by(ToolCall.id))).all()
        actions = (await session.scalars(select(AuditLog.action))).all()
        left = (await session.scalars(select(AgentCheckpoint))).all()
    assert not any(s in repr((stored.question, stored.result)) for s in (*SECRETS, CNIC))
    assert [(c.tool, c.allowed, str(c.approved_by)) for c in calls] == [
        ("extract_notice", True, "None"),
        ("draft_reply", True, str(stored.user_id)),
    ]
    assert {"agent.started", "agent.tool_used", "agent.tool_approved", "notice.reply_drafted"} <= {
        *actions
    }
    assert left == []


async def test_declined_draft_is_not_made_and_the_run_still_answers(
    client: TestClient, play: Callable[..., Script], make_account: Callable[..., Account]
) -> None:
    account = make_account()
    play(READ, DRAFT)
    ask = {"question": "Reply to it", "notice_id": await _notice(client, account)}
    run = _events(client.post(URL, json=ask, headers=account.headers))[-1][1]

    no = {"tool": "draft_reply", "approved": False}
    done = _events(client.post(f"{URL}/{run['id']}/approval", json=no, headers=account.headers))[
        -1
    ][1]

    assert (done["status"], done["draft_reply"]) == ("done", None)
    assert done["steps"][-1]["outcome"] == "declined"
    assert done["answer"]["claims"]


async def test_viewer_and_colleague_limits(
    client: TestClient,
    play: Callable[..., Script],
    make_account: Callable[..., Account],
    login_as: Callable[[str, str], tuple[str, str]],
) -> None:
    owner = make_account()
    notice_id = await _notice(client, owner)
    token, _ = login_as(*_create_user(client, owner, "viewer"))
    viewer = {"Authorization": f"Bearer {token}"}
    ask = {"question": "Reply to it", "notice_id": notice_id}
    yes = {"tool": "draft_reply", "approved": True}

    play(READ, DRAFT)
    done = _events(client.post(URL, json=ask, headers=viewer))[-1][1]
    assert done["steps"][-1]["outcome"] == "refused"
    assert done["draft_reply"] is None

    play(READ, DRAFT)
    waiting = _events(client.post(URL, json=ask, headers=owner.headers))[-1][1]
    path = f"{URL}/{waiting['id']}/approval"
    assert client.post(path, json=yes, headers=viewer).status_code == 404  # not their run


async def test_failed_run_continues_after_its_last_step(
    client: TestClient, play: Callable[..., Script], make_account: Callable[..., Account]
) -> None:
    account, script = make_account(), play(READ)
    ask = {"question": "What must I pay?", "notice_id": await _notice(client, account)}
    respond = script._respond

    def fail_after_reading(request: LLMRequest) -> str:
        script.broken = not script.actions
        return respond(request)

    script._respond = fail_after_reading
    failed = _events(client.post(URL, json=ask, headers=account.headers))
    run_id = failed[0][1]["id"]
    assert failed[-1][0] == "error"
    assert client.get(f"{URL}/{run_id}", headers=account.headers).json()["status"] == "interrupted"

    script._respond = respond
    script.broken = False
    url = f"{URL}/{run_id}/continuation"
    done = _events(client.post(url, headers=account.headers))[-1][1]

    assert done["status"] == "done"
    assert [s["tool"] for s in done["steps"]] == ["extract_notice"]  # not read a second time
    assert client.post(url, headers=account.headers).status_code == 409


async def test_run_of_a_dead_server_can_be_taken_over_but_a_live_one_cannot(
    client: TestClient, play: Callable[..., Script], make_account: Callable[..., Account], editions
) -> None:
    account = make_account()
    play()
    ask = {"question": "What is the levy rate in tax year 2026?"}
    run_id = _events(client.post(URL, json=ask, headers=account.headers))[0][1]["id"]

    async def set_running(age: timedelta) -> int:
        async with _session(account.tenant_id) as session:
            await session.execute(
                update(AgentRun).values(
                    status="running", result=None, updated_at=datetime.now(UTC) - age
                )
            )
            await session.commit()
        url = f"{URL}/{run_id}/continuation"
        return client.post(url, headers=account.headers).status_code

    assert await set_running(timedelta(minutes=1)) == 409
    assert await set_running(timedelta(hours=1)) == 200


def test_runs_are_listed_newest_first_in_pages(
    client: TestClient, play: Callable[..., Script], make_account: Callable[..., Account]
) -> None:
    account = make_account()
    play()
    for question in ("First question", f"Second, my CNIC is {CNIC}"):
        client.post(URL, json={"question": question}, headers=account.headers)

    newest = client.get(f"{URL}?limit=1", headers=account.headers).json()
    rest = client.get(f"{URL}?cursor={newest['next_cursor']}", headers=account.headers).json()

    assert newest["items"][0]["question"].startswith("Second")
    assert CNIC not in newest["items"][0]["question"]
    assert [r["question"] for r in rest["items"]] == ["First question"]
    assert rest["next_cursor"] is None


async def test_law_question_cites_the_right_edition(
    client: TestClient, play: Callable[..., Script], make_account: Callable[..., Account], editions
) -> None:
    script = play({"tool": "search_law", "query": "levy rate under section 5", "tax_year": 2026})
    ask = {"question": "What is the levy rate under section 5 in tax year 2026?"}

    done = _events(client.post(URL, json=ask, headers=make_account().headers))[-1][1]

    assert done["steps"][0]["outcome"] == "done"
    written = next(r.user for r in script.requests if "claims" in r.schema["properties"])
    assert "nine percent" in written
    assert "Not legal or tax advice" in done["disclaimer"]


async def test_other_tenants_and_colleagues_cannot_touch_a_run(
    client: TestClient,
    play: Callable[..., Script],
    make_account: Callable[..., Account],
    login_as: Callable[[str, str], tuple[str, str]],
) -> None:
    owner, stranger = make_account(), make_account()
    play(READ, DRAFT)
    notice_id = await _notice(client, owner)
    ask = {"question": "Reply to it", "notice_id": notice_id}
    run_id = _events(client.post(URL, json=ask, headers=owner.headers))[0][1]["id"]
    yes = {"tool": "draft_reply", "approved": True}

    assert client.get(f"{URL}/{run_id}", headers=stranger.headers).status_code == 404
    token, _ = login_as(*_create_user(client, owner, "admin"))
    colleague = {"Authorization": f"Bearer {token}"}
    assert [r["id"] for r in _list(client, owner.headers)] == [run_id]
    assert _list(client, colleague) == _list(client, stranger.headers) == []
    for path, body in (("approval", yes), ("continuation", None)):
        response = client.post(f"{URL}/{run_id}/{path}", json=body, headers=stranger.headers)
        assert response.status_code == 404
    assert client.post(URL, json=ask, headers=stranger.headers).status_code == 404

    async with _session(stranger.tenant_id) as session:
        for table in ("agent_runs", "tool_calls", "agent_checkpoints", "agent_checkpoint_writes"):
            count = await session.scalar(text(f"SELECT count(*) FROM {table}"))  # noqa: S608
            assert count == 0, table
            if table != "tool_calls":  # nobody may update those: see below
                change = text(f"UPDATE {table} SET tenant_id = tenant_id")  # noqa: S608
                assert (await session.execute(change)).rowcount == 0, table
        await session.rollback()
    async with _session(owner.tenant_id) as session:
        assert (await session.get(AgentRun, uuid.UUID(run_id))).status == "waiting"


async def test_tenant_cannot_write_a_run_for_another_tenant(
    make_account: Callable[..., Account],
) -> None:
    owner, stranger = make_account(), make_account()
    async with _session(stranger.tenant_id) as session:
        with pytest.raises(DBAPIError, match="row-level security"):
            await session.execute(
                text(
                    "INSERT INTO agent_runs (id, tenant_id, user_id, question, status) "
                    "SELECT gen_random_uuid(), :tenant, gen_random_uuid(), 'x', 'running'"
                ),
                {"tenant": owner.tenant_id},
            )


@pytest.mark.parametrize(
    "change", ["UPDATE tool_calls SET allowed = true", "DELETE FROM tool_calls"]
)
async def test_tool_call_record_cannot_be_changed(
    make_account: Callable[..., Account], change: str
) -> None:
    async with _session(make_account().tenant_id) as session:
        with pytest.raises(DBAPIError, match="permission denied"):
            await session.execute(text(change))


def test_agent_needs_a_login(client: TestClient, play: Callable[..., Script]) -> None:
    play()
    assert client.post(URL, json={"question": "What is due?"}).status_code == 401
    assert client.get(URL).status_code == 401
