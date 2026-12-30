"""What happens when the language model never produces a usable draft."""

import uuid
from datetime import date

import pytest

from kaghaz.core.errors import UpstreamUnavailableError
from kaghaz.llm.adapter import LLM, LLMRequest
from kaghaz.llm.providers.fake import FakeProvider
from kaghaz.rag.pipeline import answer_from_sources
from kaghaz.rag.schemas import GroundedAnswer, RefusalReason, RetrievedChunk, SearchText
from kaghaz.rag.timefilter import choose_tax_year

pytestmark = pytest.mark.unit
QUESTION = "What is the fee for an appeal?"


async def _answer(provider: FakeProvider) -> GroundedAnswer:
    passage = RetrievedChunk(
        chunk_id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        document_title="Income Tax Ordinance, 2001",
        hierarchy={},
        text="The fee is Rs. 5,000.",
        page_start=1,
        page_end=1,
        score=1.0,
    )
    return await answer_from_sources(
        LLM(provider, timeout_seconds=5),
        QUESTION,
        [passage],
        year=choose_tax_year(QUESTION, today=date(2026, 12, 30)),
        search=SearchText(QUESTION),
    )


async def test_a_reply_that_is_cut_off_every_time_is_a_refusal_not_an_error() -> None:
    answer = await _answer(FakeProvider(lambda _: '{"claims": [{"text": "The fee'))

    assert answer.refusal is RefusalReason.NOT_IN_SOURCES
    assert answer.claims == ()


async def test_a_model_that_is_down_is_still_an_error() -> None:
    def down(_: LLMRequest) -> str:
        raise UpstreamUnavailableError("down")

    with pytest.raises(UpstreamUnavailableError):
        await _answer(FakeProvider(down))
