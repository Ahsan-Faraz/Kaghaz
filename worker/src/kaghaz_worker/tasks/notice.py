"""Read an uploaded notice: mask it, fill in its fields, explain it."""

from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from celery import Task
from sqlalchemy.exc import DBAPIError, OperationalError

from kaghaz.ingest.hold import ensure_scanned
from kaghaz.jobs.queue import NOTICE_TASK
from kaghaz.modules.notices.processing import read_notice as run_reading
from kaghaz_worker.celery_app import celery_app
from kaghaz_worker.runtime import WorkerRuntime, get_runtime

_PAKISTAN = ZoneInfo("Asia/Karachi")


async def _run(runtime: WorkerRuntime, document_id: UUID, tenant_id: UUID) -> str:
    today = datetime.now(_PAKISTAN).date()
    async with runtime.session_for(tenant_id) as session:
        # Uploads from before the scan existed are scanned now.
        await ensure_scanned(session, runtime.store, document_id)
        status = await run_reading(
            session,
            runtime.llm(),
            runtime.cipher(),
            document_id,
            names=runtime.names(),
            today=today,
        )
    return status.value


@celery_app.task(
    bind=True,
    name=NOTICE_TASK,
    autoretry_for=(OperationalError, DBAPIError, ConnectionError),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=5,
)
def read_notice(_self: Task[..., str], document_id: str, tenant_id: str) -> str:
    """Read one notice of a tenant. Running it twice gives one result."""
    runtime = get_runtime()
    return runtime.loop.run_until_complete(_run(runtime, UUID(document_id), UUID(tenant_id)))
