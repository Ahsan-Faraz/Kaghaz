"""MCP server settings (env prefix KAGHAZ_MCP_)."""

from typing import Self

from pydantic import Field, HttpUrl, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_THIS_COMPUTER = frozenset({"localhost", "127.0.0.1", "[::1]", "host.docker.internal"})


class McpSettings(BaseSettings):
    """Where the Kaghaz API lives and the tenant API key to call it with.

    Read from the environment only: the program is started from any folder, and a ``.env`` found
    there could send the key somewhere else.
    """

    model_config = SettingsConfigDict(env_prefix="KAGHAZ_MCP_", extra="ignore")

    api_base_url: HttpUrl = HttpUrl("http://127.0.0.1:8000")
    api_key: SecretStr = Field(min_length=1)
    # A search waits for its turn while Kaghaz answers another question.
    timeout_seconds: float = 120.0

    @model_validator(mode="after")
    def _key_stays_private(self) -> Self:
        if self.api_base_url.scheme != "https" and self.api_base_url.host not in _THIS_COMPUTER:
            raise ValueError("api_base_url must use https unless Kaghaz runs on this computer")
        return self
