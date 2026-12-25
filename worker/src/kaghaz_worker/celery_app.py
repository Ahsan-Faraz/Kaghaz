"""Celery application. Reliability settings follow STANDARDS.md section 7."""

from celery import Celery
from celery.signals import worker_process_init

from kaghaz.core.config import get_settings
from kaghaz.core.logging import configure_logging
from kaghaz.jobs.queue import INGEST_QUEUE

TASK_MODULES = [
    "kaghaz_worker.tasks.ingest",
    "kaghaz_worker.tasks.index",
    "kaghaz_worker.tasks.notice",
]


def create_celery() -> Celery:
    """Build the Celery app with safe defaults (late ack, prefetch 1, time limits, JSON only)."""
    settings = get_settings()
    broker = str(settings.redis_url)
    app = Celery("kaghaz", broker=broker, backend=broker, include=TASK_MODULES)
    app.conf.update(
        task_serializer="json",
        accept_content=["json"],  # never pickle: payloads are untrusted
        result_serializer="json",
        task_acks_late=True,
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,
        task_soft_time_limit=1800,
        task_time_limit=2100,
        result_expires=86_400,
        broker_connection_retry_on_startup=True,
        task_default_queue=INGEST_QUEUE,
        timezone="UTC",
    )
    return app


celery_app = create_celery()


@worker_process_init.connect
def _init_process(**_kwargs: object) -> None:
    """Configure logging and build per-process resources once (never per task)."""
    from kaghaz_worker.runtime import get_runtime  # noqa: PLC0415  # reason: avoid import cycle

    configure_logging(get_settings().log_level)
    get_runtime()
