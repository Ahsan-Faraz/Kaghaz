"""Build the configured language model."""

from kaghaz.core.config import Settings
from kaghaz.llm.adapter import LLM
from kaghaz.llm.providers.ollama import OllamaProvider


def create_llm(settings: Settings) -> LLM:
    """The model named in the settings.

    Raises:
        NotImplementedError: Hosted providers are added with the public demo (build step 7).
    """
    if settings.llm_provider != "ollama":
        raise NotImplementedError(f"LLM provider {settings.llm_provider!r} is not available yet")
    provider = OllamaProvider(
        settings.ollama_base_url, settings.llm_model, context_tokens=settings.llm_context_tokens
    )
    return LLM(provider, timeout_seconds=settings.llm_timeout_seconds)
