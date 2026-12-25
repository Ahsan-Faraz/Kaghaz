"""Ingestion task.

Idempotent (keyed by document id); transient DB/broker errors retry with backoff.
"""

from uuid import UUID

from celery import Task
from sqlalchemy.exc import DBAPIError, OperationalError

from kaghaz.core.enums import DocumentStatus
from kaghaz.ingest.pipeline import ingest_document as run_pipeline
from kaghaz.jobs.queue import (
    EMBED_QUEUE,
    INDEX_TASK,
    INGEST_QUEUE,
    INGEST_TASK,
    NOTICE_TASK,
)
from kaghaz_worker.celery_app import celery_app
from kaghaz_worker.runtime import WorkerRuntime, get_runtime


async def _run(runtime: WorkerRuntime, document_id: UUID, tenant_id: UUID | None) -> str:
    async with runtime.session_for(tenant_id) as session:
        status = await run_pipeline(
            session, runtime.store, document_id, options=runtime.options, layout=runtime.layout()
        )
    return status.value


@celery_app.task(
    bind=True,
    name=INGEST_TASK,
    autoretry_for=(OperationalError, DBAPIError, ConnectionError),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=5,
)
def ingest_document(self: Task[..., str], document_id: str, tenant_id: str | None) -> str:
    """Parse, OCR and persist the next slice of a document; re-queue until it is done.

    Re-queueing (rather than one long task) keeps every run far below the time limit and
    lets other documents, such as a tenant's notice, interleave with a large statute.
    """
    runtime = get_runtime()
    status = runtime.loop.run_until_complete(
        _run(runtime, UUID(document_id), UUID(tenant_id) if tenant_id else None)
    )
    if status == DocumentStatus.PROCESSING.value:
        self.apply_async(args=(document_id, tenant_id), queue=INGEST_QUEUE)
    elif status == DocumentStatus.READY.value and tenant_id is not None:
        # Uploads are read as notices. They are not indexed for search (D-027).
        celery_app.send_task(NOTICE_TASK, args=(document_id, tenant_id), queue=INGEST_QUEUE)
    elif status == DocumentStatus.READY.value:
        celery_app.send_task(INDEX_TASK, args=(document_id, tenant_id), queue=EMBED_QUEUE)
    return status
