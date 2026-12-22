"""Job queue producer. Payloads carry ids only (JSON), never document content.

The API depends on the `JobQueue` protocol, so tests can substitute a recording fake.
"""

from typing import Protocol
from uuid import UUID

import anyio
from celery import Celery

INGEST_TASK = "kaghaz_worker.tasks.ingest.ingest_document"
INGEST_QUEUE = "ingest"
INDEX_TASK = "kaghaz_worker.tasks.index.index_document"
EMBED_QUEUE = "embed"


class JobQueue(Protocol):
    """Enqueue background work."""

    async def enqueue_ingest(self, document_id: UUID, tenant_id: UUID | None) -> None:
        """Ask the worker to ingest a document."""
        ...


class CeleryJobQueue:
    """Producer-only Celery client (no task code imported, so the API never imports the worker)."""

    def __init__(self, broker_url: str) -> None:
        """Connect to the broker lazily on first send."""
        self._app = Celery("kaghaz-producer", broker=broker_url)
        self._app.conf.update(
            task_serializer="json", accept_content=["json"], broker_connection_retry_on_startup=True
        )

    async def enqueue_ingest(self, document_id: UUID, tenant_id: UUID | None) -> None:
        """Send the ingest task (blocking broker I/O runs off the event loop)."""
        args = [str(document_id), str(tenant_id) if tenant_id else None]
        await anyio.to_thread.run_sync(
            lambda: self._app.send_task(INGEST_TASK, args=args, queue=INGEST_QUEUE)
        )
