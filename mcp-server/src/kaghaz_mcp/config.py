"""MCP server settings (env prefix KAGHAZ_MCP_)."""

from pydantic import HttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class McpSettings(BaseSettings):
    """Where the Kaghaz API lives and the tenant API key to call it with."""

    model_config = SettingsConfigDict(env_prefix="KAGHAZ_MCP_", env_file=".env", extra="ignore")

    api_base_url: HttpUrl = HttpUrl("http://localhost:8000")
    api_key: SecretStr
    timeout_seconds: float = 30.0
