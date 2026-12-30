"""The real API on its own database, with made-up laws and a scripted model.

The browser tests in ``web/e2e`` start it (from ``api/``: ``python -m tests.e2e.serve``). It needs
Docker, but no models, no law files and no ``.env``, and it never touches the normal database.
"""

import asyncio
import json
import os
import tempfile
import uuid
from datetime import date
from pathlib import Path

import pymupdf
import pytest
import uvicorn
from sqlalchemy import update

from kaghaz.core.config import get_settings
from kaghaz.db.models import Chunk, Document
from kaghaz.http.deps import get_embedder, get_job_queue, get_models
from kaghaz.ingest.versions import apply_versions
from kaghaz.llm.adapter import LLM, LLMRequest
from kaghaz.llm.providers.fake import FakeProvider
from kaghaz.main import create_app
from kaghaz.rag.pipeline import Models
from kaghaz.storage.files import FileStore, storage_key
from tests.conftest import BASE_ENV
from tests.integration.api import test_notices
from tests.integration.api.test_chat import WordOverlap
from tests.integration.api.test_salary_questions import HEAD, RULE, TREATMENT
from tests.integration.conftest import running_stack
from tests.integration.ingest.test_index import HashingEmbedder, _session
from tests.integration.ingest.test_versions import _add
from tests.unit.rag.test_salary import READING, ROWS

PORT = int(os.environ.get("E2E_API_PORT", "8100"))
WEB_ORIGIN = os.environ.get("E2E_WEB_ORIGIN", "http://localhost:3100")
NOTICE = os.environ.get("E2E_NOTICE_PDF")  # where the browser finds a made-up notice to upload
LEVY = "Synthetic Levy Act, 1990"
RATES = {"old": "nine", "new": "four"}


def reply(request: LLMRequest) -> str:
    """What the model would say. Only passages that were really found can be quoted."""
    wanted = request.schema["properties"]
    if "topic" in wanted:
        asked = "200,000 a month" in request.user
        known = {"salary": "200,000", "salary_period": "month"} if asked else {"topic": "other"}
        return json.dumps(READING | known)
    about_levy = "levy rate is" in request.user
    if not about_levy and "insufficient_evidence" not in wanted:
        return test_notices._reply(request)
    rate = next((r for r in RATES.values() if f"levy rate is {r} percent" in request.user), None)
    if "verdicts" in wanted:
        verdict = {"claim": 1, "evidence": f"levy rate is {rate} percent", "subject": "same"}
        return json.dumps(
            {"verdicts": [verdict | {"fact": "stated", "condition": None, "applies": "yes"}]}
        )
    asked = "levy rate" in request.user.rpartition("<question>")[2]
    claim = {"text": f"The levy rate is {rate} percent.", "citations": [1]}
    claims = [claim] if rate and asked else []
    return json.dumps(
        {"claims": claims, "insufficient_evidence": not claims, "clarifying_question": None}
    )


class InlineQueue:
    """Does the worker's job for uploaded notices in the background of this process."""

    def __init__(self) -> None:
        """Start with nothing running."""
        self._running: set[asyncio.Task[object]] = set()

    async def enqueue_ingest(self, document_id: uuid.UUID, tenant_id: uuid.UUID | None) -> None:
        """Read an upload as the worker would, with the scripted model."""
        provider = FakeProvider(reply)
        work = asyncio.create_task(
            test_notices._process(str(document_id), str(tenant_id), provider)
        )
        self._running.add(work)
        work.add_done_callback(self._running.discard)

    async def enqueue_notice(self, document_id: uuid.UUID, tenant_id: uuid.UUID) -> None:
        """Not used by the browser tests."""

    async def enqueue_index(self, document_id: uuid.UUID, tenant_id: uuid.UUID | None) -> None:
        """Not used by the browser tests."""


def _print_page(lines: list[str]) -> tuple[bytes, list[dict[str, object]]]:
    """A one-page PDF and the boxes of its lines."""
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        for n, line in enumerate(lines):
            page.insert_text((60, 90 + n * 24), line, fontsize=11)
        boxes = [
            {"page": 1, "bbox": [round(x, 1) for x in page.search_for(line)[0]]} for line in lines
        ]
        return pdf.tobytes(), boxes


async def add_laws() -> None:
    """Two editions of a made-up act with a printed page each, and the salary table."""
    store = FileStore(get_settings().storage_dir)
    async with _session(None) as session:
        for edition, year in (("old", 2025), ("new", 2026)):
            line = f"5. Levy. The levy rate is {RATES[edition]} percent of the value of goods."
            document_id = await _add(
                session,
                f"{LEVY} (up to {year})",
                [({"section": "5"}, line), ({"section": "6"}, "6. Records are kept for a year.")],
                starts=date(year, 7, 1),
            )
            pdf, boxes = _print_page([line])
            digest = uuid.uuid4().bytes * 2
            key = storage_key(None, digest.hex())
            with store.temp_file() as part:
                part.write(pdf)
            store.put(Path(part.name), key)
            await session.execute(
                update(Document)
                .where(Document.id == document_id)
                .values(storage_key=key, sha256=digest, size_bytes=len(pdf))
            )
            of_section_5 = (Chunk.document_id == document_id, Chunk.chunk_no == 1)
            await session.execute(update(Chunk).where(*of_section_5).values(bboxes=boxes))
            await session.commit()
        await _add(
            session,
            "Finance Act, 2026",
            [
                (
                    {"section": "4", "section_title": f"Amendments of the {LEVY} (I of 1990)"},
                    "(1) in section 5, for the word “nine”, the word “four” is substituted;",
                )
            ],
            kind="finance_act",
            starts=date(2026, 7, 1),
        )
        part_one = {"part": "I"}
        await _add(
            session,
            "Income Tax Ordinance, 2001 (made-up edition)",
            [(part_one, HEAD + ROWS[0]), (part_one, ROWS[1]), (part_one, TREATMENT + RULE)],
            starts=date(2025, 7, 1),
        )
        await apply_versions(session)


def main() -> None:
    """Start the databases, fill them and serve until stopped."""
    with pytest.MonkeyPatch.context() as env, tempfile.TemporaryDirectory() as storage:
        for name, value in BASE_ENV.items():
            env.setenv(name, value)
        env.setenv("KAGHAZ_CORS_ORIGINS", json.dumps([WEB_ORIGIN]))
        with running_stack(env, storage):
            asyncio.run(add_laws())
            if NOTICE:
                Path(NOTICE).parent.mkdir(parents=True, exist_ok=True)
                Path(NOTICE).write_bytes(test_notices._pdf())
            app = create_app()
            models = Models(
                HashingEmbedder(), WordOverlap(), LLM(FakeProvider(reply), timeout_seconds=5)
            )
            queue = InlineQueue()
            app.dependency_overrides[get_models] = lambda: models
            app.dependency_overrides[get_embedder] = lambda: models.embedder
            app.dependency_overrides[get_job_queue] = lambda: queue
            uvicorn.run(app, host="127.0.0.1", port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
