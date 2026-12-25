"""Chunk-and-embed task. Resumable: it re-queues itself until every chunk has a vector."""

from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from celery import Task
from sqlalchemy.exc import DBAPIError, OperationalError

from kaghaz.core.enums import DocumentKind
from kaghaz.db.models import Document
from kaghaz.ingest.embed import IndexStatus
from kaghaz.ingest.embed import index_document as run_index
from kaghaz.ingest.judgments import index_judgment
from kaghaz.jobs.queue import EMBED_QUEUE, INDEX_TASK
from kaghaz_worker.celery_app import celery_app
from kaghaz_worker.runtime import WorkerRuntime, get_runtime

_PAKISTAN = ZoneInfo("Asia/Karachi")


async def _run(runtime: WorkerRuntime, document_id: UUID, tenant_id: UUID | None) -> str:
    async with runtime.session_for(tenant_id) as session:
        document = await session.get(Document, document_id)
        if document is None or document.kind != DocumentKind.JUDGMENT:
            status = await run_index(
                session, runtime.embedder(), document_id, options=runtime.index_options
            )
        else:
            status = await index_judgment(
                session,
                runtime.embedder(),
                document_id,
                options=runtime.index_options,
                today=datetime.now(_PAKISTAN).date(),
                names=runtime.names() if tenant_id else None,
            )
    return status.value


@celery_app.task(
    bind=True,
    name=INDEX_TASK,
    autoretry_for=(OperationalError, DBAPIError, ConnectionError),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=5,
)
def index_document(self: Task[..., str], document_id: str, tenant_id: str | None) -> str:
    """Chunk a ready document and embed its next batches."""
    runtime = get_runtime()
    status = runtime.loop.run_until_complete(
        _run(runtime, UUID(document_id), UUID(tenant_id) if tenant_id else None)
    )
    if status == IndexStatus.PARTIAL.value:
        self.apply_async(args=(document_id, tenant_id), queue=EMBED_QUEUE)
    return status
