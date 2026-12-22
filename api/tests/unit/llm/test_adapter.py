import asyncio
from collections.abc import Iterator

import pytest
from pydantic import BaseModel
from tenacity import wait_none

from kaghaz.core.errors import UpstreamUnavailableError
from kaghaz.llm import adapter
from kaghaz.llm.adapter import LLM, LLMReply, LLMRequest
from kaghaz.llm.providers.fake import FakeProvider

pytestmark = pytest.mark.unit


class Reply(BaseModel):
    value: int


@pytest.fixture(autouse=True)
def _no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(adapter, "wait_exponential_jitter", lambda **_: wait_none())


async def _ask(llm: LLM) -> tuple[Reply, adapter.Usage]:
    return await llm.structured(Reply, prompt_id="t.v1", system="s", user="one two", max_tokens=9)


def _scripted(*replies: str) -> FakeProvider:
    remaining: Iterator[str] = iter(replies)
    return FakeProvider(lambda _: next(remaining))


async def test_invalid_reply_is_repaired_and_all_tokens_are_counted() -> None:
    provider = _scripted('{"value": "secret text"}', '{"value": 3}')

    reply, usage = await _ask(LLM(provider, timeout_seconds=1))

    assert reply.value == 3
    assert "value: int_parsing" in provider.requests[1].user
    assert "secret text" not in provider.requests[1].user
    assert usage.tokens_in > 2 * 2
    assert all(r.temperature == 0 for r in provider.requests)


async def test_gives_up_after_two_repairs() -> None:
    provider = _scripted("no", "still no", "never", '{"value": 1}')

    with pytest.raises(UpstreamUnavailableError):
        await _ask(LLM(provider, timeout_seconds=1))
    assert len(provider.requests) == 3


class Unreliable:
    model_id = "test/unreliable"

    def __init__(self, failures: int, *, hang: bool = False) -> None:
        self.calls, self._failures, self._hang = 0, failures, hang

    async def complete(self, request: LLMRequest) -> LLMReply:
        self.calls += 1
        if self.calls <= self._failures:
            if self._hang:
                await asyncio.sleep(60)
            raise UpstreamUnavailableError
        return LLMReply('{"value": 1}', 1, 1)


@pytest.mark.parametrize("hang", [False, True])
async def test_failures_and_timeouts_are_retried(hang: bool) -> None:
    provider = Unreliable(2, hang=hang)

    reply, _ = await _ask(LLM(provider, timeout_seconds=0.05))

    assert (reply.value, provider.calls) == (1, 3)


async def test_a_dead_model_is_reported_not_hidden() -> None:
    with pytest.raises(UpstreamUnavailableError):
        await _ask(LLM(Unreliable(9), timeout_seconds=1))
