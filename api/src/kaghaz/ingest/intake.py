"""Staging of incoming PDFs: stream to a temp file with hashing + size cap, validate, store.

Shared by tenant uploads (API) and the public-corpus CLI (worker).
"""

import shutil
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Protocol
from uuid import UUID

import anyio
import structlog

from kaghaz.security.uploads import HashingSizeLimiter, PdfInfo, validate_pdf
from kaghaz.storage.files import FileStore, storage_key

_CHUNK = 1_048_576
log = structlog.get_logger(__name__)


class AsyncReader(Protocol):
    """Minimal async byte source (FastAPI's UploadFile satisfies it)."""

    async def read(self, size: int = -1) -> bytes:
        """Read up to ``size`` bytes."""
        ...


@dataclass(frozen=True, slots=True)
class StagedPdf:
    """A validated PDF that now lives in the file store."""

    info: PdfInfo
    storage_key: str


async def stage_stream(
    store: FileStore, reader: AsyncReader, *, tenant_id: UUID | None, max_bytes: int, max_pages: int
) -> StagedPdf:
    """Stream an upload into the store. Nothing is kept if any check fails.

    Disk writes and PDF validation run in worker threads so the event loop never blocks.
    """
    limiter = HashingSizeLimiter(max_bytes)
    tmp = await anyio.to_thread.run_sync(store.temp_file)
    tmp_name = tmp.name
    try:
        with tmp:
            while chunk := await reader.read(_CHUNK):
                limiter.update(chunk)
                await anyio.to_thread.run_sync(tmp.write, chunk)
        return await anyio.to_thread.run_sync(
            partial(
                _finish, store, Path(tmp_name), limiter, tenant_id=tenant_id, max_pages=max_pages
            )
        )
    finally:
        await anyio.to_thread.run_sync(partial(_discard, tmp_name))


def stage_file(
    store: FileStore, source: Path, *, tenant_id: UUID | None, max_bytes: int, max_pages: int
) -> StagedPdf:
    """Copy a local file (public corpus) into the store after validation."""
    limiter = HashingSizeLimiter(max_bytes)
    tmp = store.temp_file()
    tmp_path = Path(tmp.name)
    try:
        with tmp, source.open("rb") as src:
            while chunk := src.read(_CHUNK):
                limiter.update(chunk)
                tmp.write(chunk)
        return _finish(store, tmp_path, limiter, tenant_id=tenant_id, max_pages=max_pages)
    finally:
        _discard(str(tmp_path))


def _finish(
    store: FileStore,
    tmp_path: Path,
    limiter: HashingSizeLimiter,
    *,
    tenant_id: UUID | None,
    max_pages: int,
) -> StagedPdf:
    info = validate_pdf(
        tmp_path, sha256_hex=limiter.hexdigest, size_bytes=limiter.size, max_pages=max_pages
    )
    key = storage_key(tenant_id, info.sha256_hex)
    staged = tmp_path.with_suffix(".pdf")
    shutil.move(tmp_path, staged)
    store.put(staged, key)
    return StagedPdf(info=info, storage_key=key)


def _discard(name: str) -> None:
    """Best-effort temp cleanup: must never mask the real outcome of the upload."""
    try:
        Path(name).unlink(missing_ok=True)
    except OSError:
        log.warning("temp_file_cleanup_failed")
