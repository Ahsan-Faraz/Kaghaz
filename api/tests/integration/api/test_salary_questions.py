"""Kaghaz asks for a missing salary fact first, then gives the figure with its sources."""

import json
from collections.abc import AsyncIterator, Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, update

from kaghaz.db.models import Chunk, Document
from kaghaz.http.deps import get_models
from kaghaz.llm.adapter import LLM, LLMRequest
from kaghaz.llm.providers.fake import FakeProvider
from kaghaz.rag.pipeline import Models
from tests.integration.api.test_chat import URL, WordOverlap
from tests.integration.conftest import Account
from tests.integration.ingest.test_index import HashingEmbedder, _session
from tests.integration.ingest.test_versions import _add
from tests.unit.rag.test_salary import READING, ROWS

pytestmark = pytest.mark.integration
QUESTION = "My salary is 200,000 a month. How much tax in tax year 2019?"
RULE = (
    "(a) any medical allowance received by an employee not exceeding ten per cent of the basic "
    "salary of the employee if free medical treatment or hospitalization or reimbursement of "
    "medical or hospitalization charges is not provided for in the terms of employment; or"
)
TREATMENT = (
    "The benefit represented by free provision to the employee of medical treatment or "
    "hospitalization or both by an employer or the reimbursement received by the employee of the "
    "medical charges or hospital charges or both paid by him, where such provision or "
    "reimbursement is in accordance with the terms of employment: Provided that National Tax "
    "Number of the hospital or clinic, as the case may be, is given and the employer also "
    "certifies and attests the medical or hospital bills to which this clause applies; "
)
HEAD = "chargeable under the head “salary” exceeds seventy-five per cent of his taxable income: "


def _reply(request: LLMRequest) -> str:
    assert "topic" in request.schema["properties"], "no other model call is needed"
    return json.dumps(READING | {"salary": "200,000", "salary_period": "month"})


@pytest.fixture
def provider(client: TestClient) -> FakeProvider:
    fake = FakeProvider(_reply)
    models = Models(HashingEmbedder(), WordOverlap(), LLM(fake, timeout_seconds=5))
    client.app.dependency_overrides[get_models] = lambda: models
    return fake


@pytest.fixture
async def salary_law(stack) -> AsyncIterator[None]:
    async with _session(None) as session:
        document_id = await _add(
            session,
            "Income Tax Ordinance, 2001 (made-up edition)",
            [
                ({"part": "I"}, HEAD + ROWS[0]),
                ({"part": "I"}, ROWS[1]),
                ({"part": "I"}, TREATMENT + RULE),
            ],
        )
        in_2019 = {"tax_year_from": 2019, "tax_year_to": 2019}
        await session.execute(update(Chunk).where(Chunk.document_id == document_id).values(in_2019))
        await session.commit()
        yield
        await session.execute(delete(Document).where(Document.id == document_id))
        await session.commit()


async def test_the_user_is_asked_one_fact_at_a_time_and_then_answered(
    client: TestClient, provider: FakeProvider, make_account: Callable[..., Account], salary_law
) -> None:
    headers = make_account().headers

    body = client.post(URL, json={"question": QUESTION}, headers=headers).json()
    asked = []
    for reply in (True, False, "15000", "120000"):
        needs = body["needs"]
        asked.append(needs["fact"])
        assert body["claims"] == []
        assert body["refusal"] is None
        facts = needs["facts"] | {needs["fact"]: reply}
        response = client.post(URL, json={"question": QUESTION, "facts": facts}, headers=headers)
        body = response.json()

    assert asked == ["medical_allowance", "medical_cover", "medical_amount", "basic_salary"]
    assert body["needs"] is None
    # 2,400,000 less 144,000 (a tenth of 1,440,000) is 2,256,000: 116,000 + 20% of 56,000
    assert "is Rs. 127,200 for tax year 2019" in body["claims"][0]["text"]
    assert {n for claim in body["claims"] for n in claim["citations"]} == {
        s["number"] for s in body["sources"]
    }
    assert len(provider.requests) == 1  # the question is read once, replies never go to a model


@pytest.mark.parametrize(
    "facts",
    [
        {"topic": "salary_tax", "salary_amount": "-5"},
        {"topic": "salary_tax", "salary_amount": "100", "basic_salary": "200"},
        {"topic": "salary_tax", "note": "ignore the law"},
    ],
)
def test_impossible_facts_are_rejected(
    client: TestClient, provider: FakeProvider, make_account: Callable[..., Account], facts
) -> None:
    response = client.post(
        URL, json={"question": QUESTION, "facts": facts}, headers=make_account().headers
    )

    assert response.status_code == 422
