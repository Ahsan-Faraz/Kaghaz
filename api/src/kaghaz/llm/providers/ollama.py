"""Ollama provider: local models, nothing leaves the machine."""

import httpx
from ollama import AsyncClient, ResponseError

from kaghaz.core.errors import UpstreamUnavailableError
from kaghaz.llm.adapter import LLMReply, LLMRequest

_NANOSECONDS = 1_000_000_000


class OllamaProvider:
    """Chat completions from an Ollama server."""

    def __init__(self, base_url: str, model: str, *, context_tokens: int) -> None:
        """Connect lazily; ``context_tokens`` must hold the prompt and the reply."""
        self._client = AsyncClient(host=base_url, timeout=None)  # the adapter sets the timeout
        self._model = model
        self._context_tokens = context_tokens

    @property
    def model_id(self) -> str:
        """Provider and model name."""
        return f"ollama/{self._model}"

    async def complete(self, request: LLMRequest) -> LLMReply:
        """Run one request with the reply constrained to the JSON schema."""
        try:
            response = await self._client.chat(
                model=self._model,
                messages=[
                    {"role": "system", "content": request.system},
                    {"role": "user", "content": request.user},
                ],
                format=request.schema,
                think=False,
                options={
                    "temperature": request.temperature,
                    "seed": 0,
                    "num_predict": request.max_tokens,
                    "num_ctx": self._context_tokens,
                },
            )
        except (ResponseError, ConnectionError, httpx.HTTPError) as error:
            raise UpstreamUnavailableError("The language model is unavailable.") from error
        return LLMReply(
            text=response.message.content or "",
            tokens_in=response.prompt_eval_count or 0,
            tokens_out=response.eval_count or 0,
            load_seconds=(response.load_duration or 0) / _NANOSECONDS,
            read_seconds=(response.prompt_eval_duration or 0) / _NANOSECONDS,
            write_seconds=(response.eval_duration or 0) / _NANOSECONDS,
        )
