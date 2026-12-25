"""Per-process worker resources: one event loop, DB engines, file store, layout model.

Celery's solo pool runs tasks on one thread, so a single long-lived event loop is reused for
every task (asyncpg pools are bound to the loop that created their connections).
"""

import asyncio
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from kaghaz.core.config import Settings, get_settings
from kaghaz.core.trace import Sink
from kaghaz.db.rls import bind_tenant
from kaghaz.db.session import create_engine, create_sessionmaker
from kaghaz.ingest.embed import IndexOptions
from kaghaz.ingest.layout import DoclingLayoutAnalyzer, LayoutAnalyzer
from kaghaz.ingest.pipeline import IngestOptions
from kaghaz.llm.adapter import LLM
from kaghaz.llm.factory import create_llm
from kaghaz.ml.embedder import Embedder, SentenceTransformerEmbedder
from kaghaz.ml.name_finder import TransformerNameFinder
from kaghaz.ml.reranker import CrossEncoderReranker, Reranker
from kaghaz.observability.tracing import create_sink
from kaghaz.privacy.crypto import PiiCipher
from kaghaz.privacy.names import NameModel
from kaghaz.privacy.pii import mask_identifiers
from kaghaz.rag.pipeline import Models
from kaghaz.storage.files import FileStore


@dataclass
class WorkerRuntime:
    """Resources shared by every task in this process."""

    settings: Settings
    loop: asyncio.AbstractEventLoop
    tenant_sessions: async_sessionmaker[AsyncSession]
    public_sessions: async_sessionmaker[AsyncSession] | None
    store: FileStore
    trace_sink: Sink | None = None  # None: timings go to the log only
    _layout: LayoutAnalyzer | None = field(default=None, init=False)
    _embedder: Embedder | None = field(default=None, init=False)
    _reranker: Reranker | None = field(default=None, init=False)
    _llm: LLM | None = field(default=None, init=False)
    _names: NameModel | None = field(default=None, init=False)

    @property
    def options(self) -> IngestOptions:
        """Ingestion tunables."""
        return IngestOptions(
            ocr_dpi=self.settings.ocr_dpi,
            ocr_languages=self.settings.ocr_languages,
            ocr_min_chars=self.settings.ocr_min_chars,
            pages_per_run=self.settings.ingest_pages_per_task,
        )

    @property
    def index_options(self) -> IndexOptions:
        """Chunking and embedding tunables."""
        return IndexOptions(
            batch_size=self.settings.embed_batch_size,
            batches_per_run=self.settings.embed_batches_per_task,
            min_ocr_confidence=self.settings.ocr_min_confidence,
        )

    def embedder(self) -> Embedder:
        """Embedding model, loaded on first use and then reused."""
        if self._embedder is None:
            self._embedder = SentenceTransformerEmbedder(
                self.settings.embedding_model, batch_size=self.settings.embed_batch_size
            )
        return self._embedder

    def models(self) -> Models:
        """Everything needed to answer a question, loaded on first use and then reused."""
        if self._reranker is None:
            self._reranker = CrossEncoderReranker(self.settings.reranker_model)
        return Models(self.embedder(), self._reranker, self.llm())

    def llm(self) -> LLM:
        """The language model client. It runs in Ollama, so this loads nothing here."""
        if self._llm is None:
            self._llm = create_llm(self.settings)
        return self._llm

    def cipher(self) -> PiiCipher:
        """Encrypts the personal details found in uploads."""
        return PiiCipher(self.settings.pii_encryption_keys.get_secret_value())

    def names(self) -> NameModel:
        """Name-finding model for masking uploads, loaded on first use and then reused."""
        if self._names is None:
            self._names = TransformerNameFinder(self.settings.name_model)
        return self._names

    def layout(self) -> LayoutAnalyzer | None:
        """Docling analyzer, created on first use and then reused (models load once)."""
        if self.settings.layout_engine == "none":
            return None
        if self._layout is None:
            self._layout = DoclingLayoutAnalyzer()
        return self._layout

    def session_for(self, tenant_id: UUID | None) -> AsyncSession:
        """Tenant documents use the RLS-bound app role; public ones the ingest role."""
        if tenant_id is None:
            if self.public_sessions is None:
                raise RuntimeError("KAGHAZ_INGEST_DATABASE_URL is required for public documents")
            return self.public_sessions()
        session = self.tenant_sessions()
        bind_tenant(session, tenant_id)
        return session


_runtime: WorkerRuntime | None = None


def get_runtime() -> WorkerRuntime:
    """The process runtime (created on first call)."""
    global _runtime  # noqa: PLW0603  # reason: one runtime per worker process
    if _runtime is None:
        settings = get_settings()
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        public = (
            create_sessionmaker(create_engine(str(settings.ingest_database_url), pool_size=2))
            if settings.ingest_database_url
            else None
        )
        _runtime = WorkerRuntime(
            settings=settings,
            loop=loop,
            tenant_sessions=create_sessionmaker(
                create_engine(str(settings.database_url), pool_size=2)
            ),
            public_sessions=public,
            store=FileStore(settings.storage_dir),
            trace_sink=create_sink(settings, mask=mask_identifiers),
        )
    return _runtime
