"""Upload -> validate -> store -> queue -> pipeline -> pages/lines, and document isolation."""

import uuid
from collections.abc import Callable

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from kaghaz.core.config import get_settings
from kaghaz.core.enums import DocumentKind, DocumentStatus
from kaghaz.db.models import Document, Page
from kaghaz.db.rls import bind_tenant
from kaghaz.db.session import create_engine, create_sessionmaker
from kaghaz.ingest.intake import stage_file
from kaghaz.ingest.pipeline import IngestOptions, ingest_document, refresh_tables
from kaghaz.storage.files import FileStore

pytestmark = pytest.mark.integration
OPTIONS = IngestOptions(ocr_dpi=300, ocr_languages="eng", ocr_min_chars=25)


def _upload(client: TestClient, account, data: bytes, name: str = "notice.pdf"):
    return client.post(
        "/api/v1/documents",
        headers=account.headers,
        files={"file": (name, data, "application/pdf")},
    )


async def _run_pipeline(
    document_id: str, tenant_id: str | None, options: IngestOptions = OPTIONS
) -> DocumentStatus:
    settings = get_settings()
    url = settings.ingest_database_url if tenant_id is None else settings.database_url
    engine = create_engine(str(url), pool_size=1)
    try:
        async with create_sessionmaker(engine)() as session:
            if tenant_id is not None:
                bind_tenant(session, uuid.UUID(tenant_id))
            return await ingest_document(
                session,
                FileStore(settings.storage_dir),
                uuid.UUID(document_id),
                options=options,
                layout=None,
            )
    finally:
        await engine.dispose()


async def test_upload_is_queued_then_ingested_with_pages_and_bboxes(
    client: TestClient, make_account: Callable[..., object], queue, digital_pdf: bytes
) -> None:
    account = make_account()

    created = _upload(client, account, digital_pdf, "../../FBR Notice.pdf")
    doc = created.json()
    status = await _run_pipeline(doc["id"], account.tenant_id)
    detail = client.get(f"/api/v1/documents/{doc['id']}", headers=account.headers).json()
    pages = client.get(f"/api/v1/documents/{doc['id']}/pages", headers=account.headers).json()
    lines = client.get(
        f"/api/v1/documents/{doc['id']}/pages/1/lines", headers=account.headers
    ).json()

    assert created.status_code == 202
    assert doc["status"] == "queued"
    assert doc["title"] == "FBR Notice"
    assert doc["is_public"] is False
    assert "storage_key" not in doc
    assert "sha256" not in doc
    assert queue.ingest_calls == [(uuid.UUID(doc["id"]), uuid.UUID(account.tenant_id))]
    assert status is DocumentStatus.READY
    assert detail["status"] == "ready"
    assert detail["pages_processed"] == 3
    assert [p["page_no"] for p in pages] == [1, 2, 3]
    assert not any(p["ocr_used"] for p in pages)
    assert lines[1]["text"] == "Section 114. Return of income."
    assert len(lines[1]["bbox"]) == 4
    assert lines[1]["source"] == "pdf"


def test_duplicate_upload_returns_existing_document(
    client: TestClient, make_account, queue, digital_pdf: bytes
) -> None:
    account = make_account()

    first = _upload(client, account, digital_pdf)
    second = _upload(client, account, digital_pdf)

    assert first.status_code == 202
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]
    assert len(queue.ingest_calls) == 1


@pytest.mark.security
@pytest.mark.parametrize(
    ("payload", "status_code"),
    [(b"MZ\x90 not a pdf", 422), (b"%PDF-1.7 broken", 422)],
    ids=["exe-renamed", "truncated"],
)
def test_invalid_uploads_are_rejected_and_not_queued(
    client: TestClient, make_account, queue, payload: bytes, status_code: int
) -> None:
    account = make_account()

    response = _upload(client, account, payload)

    assert response.status_code == status_code
    assert response.headers["content-type"] == "application/problem+json"
    assert queue.ingest_calls == []


@pytest.mark.security
def test_encrypted_upload_is_rejected(
    client: TestClient, make_account, encrypted_pdf: bytes
) -> None:
    assert _upload(client, make_account(), encrypted_pdf).status_code == 422


@pytest.mark.security
def test_oversized_upload_is_rejected_before_parsing(client: TestClient, make_account) -> None:
    too_big = b"%PDF-1.7\n" + b"0" * ((get_settings().max_upload_mb + 2) * 1_048_576)

    assert _upload(client, make_account(), too_big).status_code == 413


@pytest.mark.security
def test_viewer_cannot_upload(
    client: TestClient, make_account, login_as, digital_pdf: bytes
) -> None:
    admin = make_account()
    email = f"viewer-{uuid.uuid4().hex[:8]}@example.com"
    client.post(
        "/api/v1/users",
        headers=admin.headers,
        json={"email": email, "password": "long-enough-password", "role": "viewer"},
    )
    access, _ = login_as(email, "long-enough-password")

    response = client.post(
        "/api/v1/documents",
        headers={"Authorization": f"Bearer {access}"},
        files={"file": ("n.pdf", digital_pdf, "application/pdf")},
    )

    assert response.status_code == 403


@pytest.mark.security
def test_other_tenant_cannot_see_document_or_file(
    client: TestClient, make_account, digital_pdf: bytes
) -> None:
    owner, intruder = make_account("Owner Co"), make_account("Intruder Co")
    doc_id = _upload(client, owner, digital_pdf).json()["id"]

    paths = ["", "/pages", "/pages/1/lines", "/file"]
    codes = {
        p: client.get(f"/api/v1/documents/{doc_id}{p}", headers=intruder.headers).status_code
        for p in paths
    }
    listed = client.get("/api/v1/documents", headers=intruder.headers).json()["items"]

    assert set(codes.values()) == {404}
    assert doc_id not in {d["id"] for d in listed}


def test_owner_can_download_original_pdf(
    client: TestClient, make_account, digital_pdf: bytes
) -> None:
    owner = make_account()
    doc_id = _upload(client, owner, digital_pdf).json()["id"]

    response = client.get(f"/api/v1/documents/{doc_id}/file", headers=owner.headers)

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"].startswith("inline")
    assert response.content == digital_pdf


@pytest.mark.security
async def test_public_corpus_is_readable_but_not_writable_by_tenants(
    client: TestClient, make_account, tmp_path, digital_pdf: bytes
) -> None:
    settings = get_settings()
    source = tmp_path / "ordinance.pdf"
    source.write_bytes(digital_pdf + b"\n% public copy\n")  # distinct bytes from tenant uploads
    staged = stage_file(
        FileStore(settings.storage_dir), source, tenant_id=None, max_bytes=10_000_000, max_pages=100
    )
    engine = create_engine(str(settings.ingest_database_url), pool_size=1)
    try:
        async with create_sessionmaker(engine)() as session:
            document = Document(
                tenant_id=None,
                kind=DocumentKind.LAW.value,
                title="Synthetic Ordinance",
                source_url="https://example.com/ordinance.pdf",
                storage_key=staged.storage_key,
                sha256=bytes.fromhex(staged.info.sha256_hex),
                size_bytes=staged.info.size_bytes,
                status=DocumentStatus.QUEUED.value,
                page_count=staged.info.page_count,
            )
            session.add(document)
            await session.commit()
            public_id = str(document.id)
    finally:
        await engine.dispose()
    assert await _run_pipeline(public_id, None) is DocumentStatus.READY

    tenant = make_account()
    listed = client.get("/api/v1/documents?scope=public", headers=tenant.headers).json()["items"]
    lines = client.get(f"/api/v1/documents/{public_id}/pages/1/lines", headers=tenant.headers)

    assert public_id in {d["id"] for d in listed if d["is_public"]}
    assert lines.status_code == 200

    app_engine = create_engine(str(settings.database_url), pool_size=1)
    try:
        async with create_sessionmaker(app_engine)() as session:
            bind_tenant(session, uuid.UUID(tenant.tenant_id))
            result = await session.execute(
                update(Document).where(Document.id == uuid.UUID(public_id)).values(title="hacked")
            )
            assert result.rowcount == 0  # type: ignore[attr-defined]
            with pytest.raises(DBAPIError):
                await session.execute(text("DELETE FROM documents WHERE tenant_id IS NULL"))
    finally:
        await app_engine.dispose()


def _pdf_with_table() -> bytes:
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((60, 80), "The rate of tax is set out in the following Table, namely:")
        for n, value in enumerate(("Income", "Rate of Tax", "Above Rs. 100", "3%")):
            x, y = 60 + n % 2 * 150, 100 + n // 2 * 30
            page.draw_rect(pymupdf.Rect(x, y, x + 150, y + 30))
            page.insert_text((x + 5, y + 18), value, fontsize=9)
        return bytes(pdf.tobytes())


async def test_tables_are_stored_and_can_be_read_again(client: TestClient, make_account) -> None:
    account = make_account()
    doc_id = uuid.UUID(_upload(client, account, _pdf_with_table()).json()["id"])
    await _run_pipeline(str(doc_id), account.tenant_id)
    settings = get_settings()
    engine = create_engine(str(settings.database_url), pool_size=1)
    try:
        async with create_sessionmaker(engine)() as session:
            bind_tenant(session, uuid.UUID(account.tenant_id))
            stored = await session.scalar(select(Page.tables).where(Page.document_id == doc_id))
            await session.execute(update(Page).where(Page.document_id == doc_id).values(tables=[]))
            await session.commit()
            found = await refresh_tables(session, FileStore(settings.storage_dir), doc_id)
            again = await session.scalar(select(Page.tables).where(Page.document_id == doc_id))
    finally:
        await engine.dispose()

    assert stored is not None
    assert stored[0]["texts"] == ["Income", "Rate of Tax", "Above Rs. 100", "3%"]
    assert found == 1
    assert again == stored


async def test_pipeline_is_idempotent(client: TestClient, make_account, digital_pdf: bytes) -> None:
    account = make_account()
    doc_id = _upload(client, account, digital_pdf).json()["id"]

    await _run_pipeline(doc_id, account.tenant_id)
    engine = create_engine(str(get_settings().database_url), pool_size=1)
    try:
        async with create_sessionmaker(engine)() as session:
            bind_tenant(session, uuid.UUID(account.tenant_id))
            await session.execute(
                update(Document)
                .where(Document.id == uuid.UUID(doc_id))
                .values(status=DocumentStatus.QUEUED.value)
            )
            await session.commit()
    finally:
        await engine.dispose()
    await _run_pipeline(doc_id, account.tenant_id)
    pages = client.get(f"/api/v1/documents/{doc_id}/pages", headers=account.headers).json()

    assert [p["page_no"] for p in pages] == [1, 2, 3]


async def test_pipeline_runs_in_slices_and_resumes_where_it_stopped(
    client: TestClient, make_account, digital_pdf: bytes
) -> None:
    account = make_account()
    doc_id = _upload(client, account, digital_pdf).json()["id"]
    two_pages = IngestOptions(ocr_dpi=300, ocr_languages="eng", ocr_min_chars=25, pages_per_run=2)

    first = await _run_pipeline(doc_id, account.tenant_id, two_pages)
    midway = client.get(f"/api/v1/documents/{doc_id}", headers=account.headers).json()
    second = await _run_pipeline(doc_id, account.tenant_id, two_pages)
    pages = client.get(f"/api/v1/documents/{doc_id}/pages", headers=account.headers).json()

    assert first is DocumentStatus.PROCESSING
    assert midway["status"] == "processing"
    assert midway["pages_processed"] == 2
    assert second is DocumentStatus.READY
    assert [p["page_no"] for p in pages] == [1, 2, 3]
