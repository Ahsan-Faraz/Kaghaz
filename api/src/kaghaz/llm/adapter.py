"""Provider-agnostic LLM adapter: timeouts, retries, structured output, token and cost logging.

Every model call in Kaghaz goes through :meth:`LLM.structured`. Replies are data: they are
validated against a Pydantic model and never executed.
"""

import asyncio
import time
from dataclasses import dataclass
from typing import Any, Protocol

import structlog
from pydantic import BaseModel, ValidationError
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

from kaghaz.core.errors import UnusableReplyError, UpstreamUnavailableError
from kaghaz.core.trace import Step, step
from kaghaz.llm.pricing import api_equivalent_usd

log = structlog.get_logger(__name__)
_ATTEMPTS = 3
_MAX_REPAIRS = 2
_REPAIR = (
    "\n\nYour previous reply did not match the required JSON schema ({problems}). "
    "Reply again with valid JSON only."
)


@dataclass(frozen=True, slots=True)
class LLMRequest:
    """One completion request, independent of the provider."""

    system: str
    user: str
    schema: dict[str, Any]  # reason: JSON Schema is arbitrary JSON
    max_tokens: int
    temperature: float = 0.0


@dataclass(frozen=True, slots=True)
class LLMReply:
    """Raw provider reply."""

    text: str
    tokens_in: int
    tokens_out: int
    # Where the time went, if the provider says: loading the model, reading, writing.
    load_seconds: float = 0.0
    read_seconds: float = 0.0
    write_seconds: float = 0.0


class LLMProvider(Protocol):
    """A model behind some API."""

    @property
    def model_id(self) -> str:
        """Provider and model name."""
        ...

    async def complete(self, request: LLMRequest) -> LLMReply:
        """Run one request.

        Raises:
            UpstreamUnavailableError: The provider failed in a way worth retrying.
        """
        ...


@dataclass(frozen=True, slots=True)
class Usage:
    """Tokens and time spent, summed over retries of a bad reply."""

    tokens_in: int = 0
    tokens_out: int = 0
    seconds: float = 0.0

    def __add__(self, other: Usage) -> Usage:
        """Combine the usage of two calls."""
        return Usage(
            self.tokens_in + other.tokens_in,
            self.tokens_out + other.tokens_out,
            self.seconds + other.seconds,
        )


class LLM:
    """The only way to call a language model."""

    def __init__(self, provider: LLMProvider, *, timeout_seconds: float) -> None:
        """Wrap a provider with a per-attempt timeout."""
        self._provider = provider
        self._timeout = timeout_seconds

    @property
    def model_id(self) -> str:
        """Provider and model name."""
        return self._provider.model_id

    async def structured[T: BaseModel](
        self, output: type[T], *, prompt_id: str, system: str, user: str, max_tokens: int
    ) -> tuple[T, Usage]:
        """Ask for a reply shaped like ``output``, repairing invalid replies.

        Args:
            output: Pydantic model the reply must validate against.
            prompt_id: Prompt name and version, for the log.
            system: Trusted instructions.
            user: The question and sources; document text in here is untrusted data.
            max_tokens: Output limit per call.

        Returns:
            The validated reply and what it cost.

        Raises:
            UpstreamUnavailableError: The provider kept failing, or never produced a valid reply.
        """
        with step(prompt_id, kind="model", model=self.model_id) as call:
            call.keep(input=f"{system}\n\n{user}")
            return await self._structured(
                output, call, prompt_id=prompt_id, system=system, user=user, max_tokens=max_tokens
            )

    async def _structured[T: BaseModel](
        self,
        output: type[T],
        call: Step,
        *,
        prompt_id: str,
        system: str,
        user: str,
        max_tokens: int,
    ) -> tuple[T, Usage]:
        usage, problems = Usage(), ""
        for repair in range(_MAX_REPAIRS + 1):
            request = LLMRequest(
                system=system,
                user=user + (_REPAIR.format(problems=problems) if repair else ""),
                schema=output.model_json_schema(),
                max_tokens=max_tokens,
            )
            started = time.monotonic()
            reply = await self._complete(request)
            usage += Usage(reply.tokens_in, reply.tokens_out, time.monotonic() - started)
            _note(call, reply, usage, repairs=repair)
            try:
                value = output.model_validate_json(reply.text)
            except ValidationError as error:
                problems = _summary(error)
                log.warning("llm_invalid_reply", prompt=prompt_id, repair=repair, problem=problems)
                continue
            log.info(
                "llm_call",
                model=self.model_id,
                prompt=prompt_id,
                repairs=repair,
                input_size=usage.tokens_in,
                output_size=usage.tokens_out,
                seconds=round(usage.seconds, 1),
                load_seconds=round(reply.load_seconds, 1),
                read_seconds=round(reply.read_seconds, 1),
                write_seconds=round(reply.write_seconds, 1),
            )
            return value, usage
        raise UnusableReplyError("The language model did not return a usable answer.")

    async def _complete(self, request: LLMRequest) -> LLMReply:
        retrying = AsyncRetrying(
            stop=stop_after_attempt(_ATTEMPTS),
            wait=wait_exponential_jitter(multiplier=0.5, max=8),
            retry=retry_if_exception_type(UpstreamUnavailableError),
            reraise=True,
        )
        async for attempt in retrying:
            with attempt:
                try:
                    async with asyncio.timeout(self._timeout):
                        return await self._provider.complete(request)
                except TimeoutError as error:
                    raise UpstreamUnavailableError("The language model timed out.") from error
        raise AssertionError("unreachable")  # pragma: no cover - tenacity re-raises


def _note(call: Step, reply: LLMReply, usage: Usage, *, repairs: int) -> None:
    call.keep(output=reply.text)
    call.note(
        input_size=usage.tokens_in,
        output_size=usage.tokens_out,
        cost_usd=0.0,  # every provider so far is local
        api_equivalent_usd=float(api_equivalent_usd(usage.tokens_in, usage.tokens_out)),
        repairs=repairs,
        load_seconds=round(reply.load_seconds, 2),
        read_seconds=round(reply.read_seconds, 2),
        write_seconds=round(reply.write_seconds, 2),
    )


def _summary(error: ValidationError) -> str:
    """Field names and error types only: the reply's text may quote untrusted documents."""
    return "; ".join(
        f"{'.'.join(map(str, e['loc'])) or 'reply'}: {e['type']}" for e in error.errors()[:5]
    )
