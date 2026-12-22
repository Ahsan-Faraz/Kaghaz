"""Scripted provider for tests: no network, no model."""

from collections.abc import Callable

from kaghaz.llm.adapter import LLMReply, LLMRequest


class FakeProvider:
    """Answers every request with ``respond`` and records what it was sent."""

    model_id = "fake/scripted"

    def __init__(self, respond: Callable[[LLMRequest], str]) -> None:
        """Use ``respond`` to turn a request into the reply text."""
        self._respond = respond
        self.requests: list[LLMRequest] = []

    async def complete(self, request: LLMRequest) -> LLMReply:
        """Record the request and return the scripted reply."""
        self.requests.append(request)
        text = self._respond(request)
        return LLMReply(text, tokens_in=len(request.user.split()), tokens_out=len(text.split()))
