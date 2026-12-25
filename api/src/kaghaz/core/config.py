"""Application settings. The only place that reads environment variables."""

from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, PostgresDsn, RedisDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed, validated configuration loaded from env / `.env`.

    Secrets are `SecretStr` so they never appear in reprs or logs.
    """

    model_config = SettingsConfigDict(
        env_prefix="KAGHAZ_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    environment: Literal["local", "test", "staging", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # HTTP
    cors_origins: list[str] = Field(default_factory=lambda: ["http://localhost:3000"])
    max_upload_mb: int = Field(default=25, ge=1, le=200)
    max_upload_pages: int = Field(default=300, ge=1, le=2000)
    # Public corpus files come from the operator CLI (official sources only), not tenants.
    corpus_max_mb: int = Field(default=200, ge=1, le=1000)
    corpus_max_pages: int = Field(default=5000, ge=1, le=20000)
    # Pages per ingestion task run; the task re-queues itself until the document is done.
    ingest_pages_per_task: int = Field(default=50, ge=1, le=1000)

    # Storage & ingestion
    storage_dir: str = "data/uploads"
    ocr_languages: str = "eng+urd"
    ocr_dpi: int = Field(default=300, ge=72, le=600)
    # Pages with fewer extractable characters than this are treated as scanned.
    ocr_min_chars: int = Field(default=25, ge=0)
    layout_engine: Literal["docling", "none"] = "docling"

    # Data stores (app role: no BYPASSRLS, not table owner)
    database_url: PostgresDsn
    database_pool_size: int = Field(default=10, ge=1, le=50)
    # Only the worker sets this: role kaghaz_ingest, may write the public (NULL-tenant) corpus.
    ingest_database_url: PostgresDsn | None = None
    redis_url: RedisDsn

    # Auth
    jwt_secret: SecretStr = Field(min_length=32)
    jwt_issuer: str = "kaghaz"
    jwt_audience: str = "kaghaz-api"
    access_token_minutes: int = Field(default=15, ge=1, le=60)
    refresh_token_days: int = Field(default=7, ge=1, le=30)
    refresh_cookie_secure: bool = True
    allow_signup: bool = True

    # Privacy: comma-separated Fernet keys, newest first (MultiFernet rotation)
    pii_encryption_keys: SecretStr

    # Models
    llm_provider: Literal["ollama", "anthropic", "openai", "fake"] = "ollama"
    llm_model: str = "qwen3:8b"
    ollama_base_url: str = "http://ollama:11434"
    llm_timeout_seconds: float = Field(default=300, gt=0)  # per attempt; local models are slow
    llm_context_tokens: int = Field(default=8192, ge=2048)  # must hold sources and reply
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    # Load the search and language models into the API at startup (about 5 GB of memory).
    chat_enabled: bool = True
    embedding_model: str = "BAAI/bge-m3"
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    # Finds names in the running text of uploads, so they can be masked (worker only, 0.5 GB).
    name_model: str = "Davlan/distilbert-base-multilingual-cased-ner-hrl"
    # Answering: candidates the reranker reads, and passages the model is given.
    rerank_candidates: int = Field(default=50, ge=1, le=200)
    answer_sources: int = Field(default=8, ge=1, le=20)
    # Passages the reranker scores below this are dropped; none left means refusal.
    answer_min_score: float = Field(default=0.0, ge=0, le=1)
    embed_batch_size: int = Field(default=16, ge=1, le=256)
    # Batches per index task run; the task re-queues itself until every chunk has a vector.
    embed_batches_per_task: int = Field(default=20, ge=1, le=1000)
    # OCR lines below this confidence are not chunked (they stay visible in the PDF viewer).
    ocr_min_confidence: float = Field(default=0.6, ge=0, le=1)

    # Agent caps
    agent_max_steps: int = Field(default=8, ge=1, le=8)
    agent_max_cost_usd: float = Field(default=0.05, ge=0)

    # Tracing: all three or none. There is no default address, so nothing leaves by accident.
    langfuse_base_url: str | None = None
    langfuse_public_key: str | None = None
    langfuse_secret_key: SecretStr | None = None

    @model_validator(mode="after")
    def _tracing_is_complete(self) -> Self:
        secret = self.langfuse_secret_key and self.langfuse_secret_key.get_secret_value()
        given = [bool(self.langfuse_base_url), bool(self.langfuse_public_key), bool(secret)]
        if any(given) and not all(given):
            raise ValueError("set all of KAGHAZ_LANGFUSE_BASE_URL, _PUBLIC_KEY and _SECRET_KEY")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings instance (validated once)."""
    return Settings()
