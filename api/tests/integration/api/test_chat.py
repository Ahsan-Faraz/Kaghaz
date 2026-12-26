"""Asking a question over HTTP, with a real database and a scripted language model."""

import json
import uuid
from collections.abc import Callable
from dataclasses import replace
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, update

from kaghaz.core.errors import UpstreamUnavailableError
from kaghaz.core.trace import Recording
from kaghaz.db.models import Document
from kaghaz.http.deps import get_models
from kaghaz.llm.adapter import LLM, LLMRequest
from kaghaz.llm.providers.fake import FakeProvider
from kaghaz.rag.pipeline import Models
from kaghaz.rag.rulings import RULINGS
from kaghaz.security.ratelimit import CHAT_PER_USER
from tests.integration.conftest import Account
from tests.integration.ingest.test_index import HashingEmbedder, _session
from tests.integration.ingest.test_versions import _add, editions

pytestmark = [pytest.mark.integration, pytest.mark.security]
__all__ = ["editions"]  # fixture reused from the ingest tests
URL = "/api/v1/chat/answers"
QUESTION = "What is the levy rate under section 5 in tax year 2026?"


class WordOverlap:
    """Reranker stand-in: the share of question words found in the passage."""

    model_id = "overlap"

    def score(self, question: str, passages: list[str]) -> list[float]:
        words = set(question.lower().split())
        return [len(words & set(p.lower().split())) / len(words) for p in passages]


def _respond(request: LLMRequest) -> str:
    if "verdicts" in request.schema["properties"]:
        opinion = {
            "claim": 1,
            "evidence": "levy rate nine percent",
            "subject": "same",
            "fact": "stated",
        }
        return json.dumps({"verdicts": [opinion | {"condition": None, "applies": "yes"}]})
    if "nine percent" not in request.user:
        return json.dumps(
            {
                "claims": [],
                "insufficient_evidence": True,
                "clarifying_question": None,
            }
        )
    claim = {"text": "The levy rate is nine percent.", "citations": [1]}
    return json.dumps(
        {
            "claims": [claim],
            "insufficient_evidence": False,
            "clarifying_question": None,
        }
    )


@pytest.fixture
def provider(client: TestClient) -> FakeProvider:
    """The scripted model behind the endpoint."""
    fake = FakeProvider(_respond)
    models = Models(HashingEmbedder(), WordOverlap(), LLM(fake, timeout_seconds=5))
    client.app.dependency_overrides[get_models] = lambda: models
    return fake


def test_answer_cites_the_edition_of_the_year_asked_about(
    client: TestClient, provider: FakeProvider, make_account: Callable[..., Account], editions
) -> None:
    response = client.post(URL, json={"question": QUESTION}, headers=make_account().headers)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["refusal"] is None
    assert body["tax_year"] == 2026
    assert body["claims"] == [
        {
            "text": "The levy rate is nine percent.",
            "citations": [1],
            "support": "supported",
            "condition": None,
            "applies": "yes",
        }
    ]
    assert [(s["number"], s["document_id"]) for s in body["sources"]] == [(1, str(editions["old"]))]
    assert all({"page", "bbox"} == set(b) for s in body["sources"] for b in s["line_boxes"])
    assert body["sources"][0]["line_boxes"]  # the website highlights these lines
    assert body["later_amendments"] == [{"act_title": "Finance Act, 2026", "from_tax_year": 2027}]
    assert body["court_rulings"] == []
    assert "Not legal or tax advice" in body["disclaimer"]


def test_every_question_leaves_a_masked_record_with_the_id_of_its_answer(
    client: TestClient, provider: FakeProvider, make_account: Callable[..., Account], editions
) -> None:
    kept: list[Recording] = []
    resources = client.app.state.resources
    client.app.state.resources = replace(resources, trace_sink=kept.append)
    asked = {"question": f"{QUESTION} My CNIC is 00000-0000000-0."}
    try:
        body = client.post(URL, json=asked, headers=make_account().headers).json()
    finally:
        client.app.state.resources = resources

    (trace,) = kept
    assert str(trace.trace_id) == body["answer_id"]
    assert set(trace.timings()) >= {"wait", "search", "rerank", "choose", "write", "check"}
    assert trace.output == "The levy rate is nine percent."
    assert "00000-0000000-0" not in repr(trace)
    write = next(s for s in trace.steps if s.name == "write")
    assert write.steps[0].facts["model"] == "fake/scripted"
    assert "nine percent" in write.steps[0].input  # the passages the model was given


def test_question_the_law_does_not_cover_is_refused(
    client: TestClient, provider: FakeProvider, make_account: Callable[..., Account], editions
) -> None:
    question = {"question": "levy records in tax year 2027?"}

    body = client.post(URL, json=question, headers=make_account().headers).json()

    assert body["refusal"] == "not_in_sources"
    assert body["claims"] == body["sources"] == []
    assert body["clarifying_question"]


async def test_struck_down_section_is_warned_about_and_links_to_the_published_order(
    client: TestClient, provider: FakeProvider, make_account: Callable[..., Account], editions
) -> None:
    account, url = make_account(), RULINGS[0].source_url
    ask = {"question": "levy under section 7E in tax year 2027?"}

    before = client.post(URL, json=ask, headers=account.headers).json()
    async with _session(None) as session:
        order = await _add(session, "Order", [({}, "order")], kind="judgment")
        await session.execute(update(Document).where(Document.id == order).values(source_url=url))
        await session.commit()
        after = client.post(URL, json=ask, headers=account.headers).json()
        await session.execute(delete(Document).where(Document.id == order))
        await session.commit()

    assert before["refusal"] == "not_in_sources"
    assert "struck down section 7E" in before["court_rulings"][0]["text"]
    assert before["court_rulings"][0]["document_id"] is None  # judgments are not in the download
    assert before["court_rulings"][0]["source_url"] == url
    assert after["court_rulings"][0]["document_id"] == str(order)


async def test_model_never_sees_uploaded_documents(
    # Not even the owner's: uploads are not masked or scanned yet (milestones 8 and 9).
    client: TestClient,
    provider: FakeProvider,
    make_account: Callable[..., Account],
    editions,
) -> None:
    owner, stranger = make_account(), make_account()
    async with _session(owner.tenant_id) as session:
        await _add(
            session,
            "Synthetic notice",
            [({"section": "5"}, "levy rate secretword section 5")],
            kind="notice",
            starts=date(2025, 7, 1),
            tenant=uuid.UUID(owner.tenant_id),
        )

    for account in (owner, stranger):
        client.post(URL, json={"question": QUESTION}, headers=account.headers)

    sent = "".join(r.user for r in provider.requests)
    assert "nine percent" in sent
    assert "secretword" not in sent


def test_identifiers_are_masked_before_the_model_reads_the_question(
    client: TestClient, provider: FakeProvider, make_account: Callable[..., Account], editions
) -> None:
    question = {"question": f"My CNIC is 00000-0000000-0. {QUESTION}"}

    client.post(URL, json=question, headers=make_account().headers)

    assert provider.requests
    assert all("00000-0000000-0" not in r.user for r in provider.requests)


def test_asking_requires_a_login(client: TestClient, provider: FakeProvider) -> None:
    assert client.post(URL, json={"question": QUESTION}).status_code == 401
    assert provider.requests == []


@pytest.mark.parametrize("body", [{}, {"question": "  "}, {"question": "x" * 1001}])
def test_empty_or_oversized_questions_are_rejected(
    client: TestClient, provider: FakeProvider, make_account: Callable[..., Account], body
) -> None:
    assert client.post(URL, json=body, headers=make_account().headers).status_code == 422


def test_questions_are_limited_per_user(
    client: TestClient, provider: FakeProvider, make_account: Callable[..., Account]
) -> None:
    first, second = make_account(), make_account()
    question = {"question": "levy in tax year 2019?"}  # no law for the year: no model call

    codes = [
        client.post(URL, json=question, headers=first.headers).status_code
        for _ in range(CHAT_PER_USER.max_hits + 1)
    ]

    assert codes == [200] * CHAT_PER_USER.max_hits + [429]
    assert client.post(URL, json=question, headers=second.headers).status_code == 200


def test_broken_model_is_reported_and_never_answered_around(
    client: TestClient, make_account: Callable[..., Account], editions
) -> None:
    class Down:
        model_id = "down"

        async def complete(self, request: LLMRequest) -> None:
            raise UpstreamUnavailableError

    models = Models(HashingEmbedder(), WordOverlap(), LLM(Down(), timeout_seconds=1))
    client.app.dependency_overrides[get_models] = lambda: models

    response = client.post(URL, json={"question": QUESTION}, headers=make_account().headers)

    assert response.status_code == 503
    assert response.headers["content-type"] == "application/problem+json"


def test_chat_switched_off_is_unavailable(
    client: TestClient, make_account: Callable[..., Account]
) -> None:
    response = client.post(URL, json={"question": QUESTION}, headers=make_account().headers)

    assert response.status_code == 503
