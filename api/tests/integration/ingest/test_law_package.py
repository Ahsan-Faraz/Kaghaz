"""The law package newcomers download: complete, public law only, all or nothing."""

import hashlib
import uuid
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import delete, func, select, update

from kaghaz.core.config import get_settings
from kaghaz.db.models import Chunk, Document
from kaghaz.storage.files import FileStore, storage_key
from kaghaz_worker.bundle import PackageError, export_package, has_law, import_package
from kaghaz_worker.setup import ingest_dsn
from tests.integration.conftest import Account
from tests.integration.ingest.test_index import _session
from tests.integration.ingest.test_versions import _add

pytestmark = [pytest.mark.integration, pytest.mark.security]
PDF = b"%PDF-1.7 synthetic law"


async def _public_law(store: FileStore) -> uuid.UUID:
    """One published document with its PDF in the store."""
    sha = hashlib.sha256(PDF).hexdigest()
    path = store.path(storage_key(None, sha))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(PDF)
    async with _session(None) as session:
        await session.execute(delete(Document))  # leftovers of other tests have no PDF
        document = await _add(
            session, "Packed Act", [({"section": "1"}, "packed words")], starts=date(2026, 7, 1)
        )
        await session.execute(
            update(Document)
            .where(Document.id == document)
            .values(sha256=bytes.fromhex(sha), storage_key=storage_key(None, sha))
        )
        await session.commit()
    return document


async def _forget_law() -> None:
    async with _session(None) as session:
        await session.execute(delete(Document))
        await session.commit()


async def test_package_restores_the_law_and_leaves_out_private_documents(
    make_account: Callable[..., Account], tmp_path: Path
) -> None:
    owner, dsn = make_account(), ingest_dsn(get_settings())
    store, target = FileStore(tmp_path / "old"), tmp_path / "law.tar"
    document = await _public_law(store)
    async with _session(owner.tenant_id) as session:
        await _add(
            session,
            "Private notice",
            [({"section": "1"}, "secretword")],
            kind="notice",
            tenant=uuid.UUID(owner.tenant_id),
        )
    async with _session(None) as session:  # no PDF in the store: exporting it would fail
        await _add(session, "Published case", [({}, "judgeword")], kind="judgment")
        await session.commit()

    manifest = await export_package(dsn, store, target)
    assert (manifest.tables["documents"].rows, manifest.tables["chunks"].rows) == (1, 1)

    await _forget_law()
    assert not await has_law(dsn)
    new_store = FileStore(tmp_path / "new")
    await import_package(dsn, new_store, target)

    assert await has_law(dsn)
    assert new_store.path(storage_key(None, manifest.files[0])).read_bytes() == PDF
    async with _session(None) as session:
        chunk = (await session.scalars(select(Chunk).where(Chunk.document_id == document))).one()
        words = select(func.count()).where(Chunk.tsv.op("@@")(func.to_tsquery("packed")))
        assert "packed words" in chunk.text
        assert await session.scalar(words) == 1  # the full-text column is rebuilt
    await _forget_law()


async def test_damaged_package_changes_nothing(stack: object, tmp_path: Path) -> None:
    dsn, store, target = ingest_dsn(get_settings()), FileStore(tmp_path / "s"), tmp_path / "law.tar"
    await _public_law(store)
    await export_package(dsn, store, target)
    await _forget_law()
    target.write_bytes(target.read_bytes().replace(PDF, PDF[:-1] + b"X"))

    with pytest.raises(PackageError, match="damaged"):
        await import_package(dsn, FileStore(tmp_path / "new"), target)
    assert not await has_law(dsn)
