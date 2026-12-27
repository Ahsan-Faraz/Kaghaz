"""Upload -> pages -> masked reading -> notice API, with a scripted model."""

import json
import uuid
from datetime import date

import pymupdf
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from kaghaz.core.config import get_settings
from kaghaz.core.enums import NoticeStatus
from kaghaz.core.errors import UpstreamUnavailableError
from kaghaz.core.types import NamedSpan
from kaghaz.db.models import Notice
from kaghaz.db.rls import bind_tenant
from kaghaz.db.session import create_engine, create_sessionmaker
from kaghaz.ingest.pipeline import IngestOptions, ingest_document
from kaghaz.llm.adapter import LLM, LLMRequest
from kaghaz.llm.providers.fake import FakeProvider
from kaghaz.modules.notices.processing import read_notice
from kaghaz.privacy.crypto import PiiCipher
from kaghaz.storage.files import FileStore

pytestmark = [pytest.mark.integration, pytest.mark.security]
LINES = [
    "Regional Tax Office, Lahore",
    "Name: Testa Personova",
    "CNIC: 00000-0000000-0",
    "Date: 05-06-2026",
    "Pay Rs. 250,000 for the tax year 2024 under section 138(1) of the Income Tax Ordinance, 2001",
    "on or before 20-06-2026. A plot was bought from Samplea Otherova.",
]
SECRETS = ("Testa", "Personova", "00000-0000000-0", "Samplea", "Otherova")


class _Names:
    """Stands in for the name-finding model: knows the one unlabelled name."""

    def find(self, text: str) -> list[NamedSpan]:
        start = text.index("Samplea Otherova")
        return [NamedSpan("PER", start, start + len("Samplea Otherova"), 1.0)]


def _pdf() -> bytes:
    with pymupdf.open() as doc:
        page = doc.new_page()
        for n, line in enumerate(LINES):
            page.insert_text((60, 80 + n * 20), line, fontsize=9)
        return doc.tobytes()


def _reply(request: LLMRequest) -> str:
    wanted = request.schema["properties"]
    if "planted" in wanted:
        return json.dumps({"planted": False, "quote": None})
    if "notice_type" in wanted:
        return json.dumps(
            {
                "notice_type": "recovery", "law": "income_tax",
                "issuing_office": "Regional Tax Office, Lahore", "section_invoked": ["138(1)"],
                "tax_year": 2024, "issue_date": "2026-06-05", "deadline": "2026-06-20",
                "days_allowed": None, "amount_demanded_pkr": 250000,
                "required_actions": ["[NAME_1] must pay Rs. 250,000."], "documents_requested": [],
            }
        )  # fmt: skip
    if "claims" in wanted:
        claim = {"text": "You must pay Rs. 250,000 by 20-06-2026.", "citations": [1]}
        return json.dumps({"claims": [claim]})
    verdict = {
        "claim": 1, "evidence": "Pay Rs. 250,000 for the tax year 2024", "subject": "same",
        "fact": "stated", "condition": None, "applies": "yes",
    }  # fmt: skip
    return json.dumps({"verdicts": [verdict]})


async def _process(document_id: str, tenant_id: str, provider: FakeProvider) -> NoticeStatus:
    settings = get_settings()
    engine = create_engine(str(settings.database_url), pool_size=1)
    try:
        async with create_sessionmaker(engine)() as session:
            bind_tenant(session, uuid.UUID(tenant_id))
            await ingest_document(
                session,
                FileStore(settings.storage_dir),
                uuid.UUID(document_id),
                options=IngestOptions(ocr_dpi=300, ocr_languages="eng", ocr_min_chars=5),
                layout=None,
            )
            return await read_notice(
                session,
                LLM(provider, timeout_seconds=5),
                PiiCipher(settings.pii_encryption_keys.get_secret_value()),
                uuid.UUID(document_id),
                names=_Names(),
                today=date(2026, 6, 10),
            )
    finally:
        await engine.dispose()


def _upload(client: TestClient, account) -> str:
    response = client.post(
        "/api/v1/documents",
        headers=account.headers,
        files={"file": ("notice.pdf", _pdf(), "application/pdf")},
    )
    return response.json()["id"]


async def _sql(tenant_id: str, statement: str):
    engine = create_engine(str(get_settings().database_url), pool_size=1)
    try:
        async with create_sessionmaker(engine)() as session:
            bind_tenant(session, uuid.UUID(tenant_id))
            result = await session.execute(text(statement))
            return result.all() if result.returns_rows else result.rowcount
    finally:
        await engine.dispose()


async def test_only_masked_text_reaches_the_model_and_the_table(
    client: TestClient, make_account
) -> None:
    account = make_account()
    provider = FakeProvider(_reply)

    status = await _process(_upload(client, account), account.tenant_id, provider)
    stored = await _sql(account.tenant_id, "SELECT extracted::text FROM notices")
    encrypted = await _sql(account.tenant_id, "SELECT placeholder, value_encrypted FROM pii_maps")
    notice_id = client.get("/api/v1/notices", headers=account.headers).json()["items"][0]["id"]
    read = client.get(f"/api/v1/notices/{notice_id}", headers=account.headers).json()

    sent = "".join(request.user for request in provider.requests)
    assert status is NoticeStatus.READY
    assert len(provider.requests) == 4
    assert not any(secret in sent + stored[0][0] for secret in SECRETS)
    assert {row[0] for row in encrypted} == {"[NAME_1]", "[NAME_2]", "[CNIC_1]"}
    assert not any(b"Testa" in row[1] for row in encrypted)
    # The owner sees the original name again.
    fields = read["content"]["fields"]
    assert fields["required_actions"] == ["Testa Personova must pay Rs. 250,000."]
    assert fields["deadline"] == "2026-06-20"
    assert read["risk_level"] == "high"
    assert isinstance(read["days_left"], int)
    assert read["content"]["explanation"][0]["citations"] == [1]
    assert read["content"]["sources"][0]["is_notice"]


async def test_a_model_failure_can_be_requested_again(
    client: TestClient, make_account, queue
) -> None:
    account = make_account()

    def broken(_: LLMRequest) -> str:
        raise UpstreamUnavailableError

    document_id = _upload(client, account)
    status = await _process(document_id, account.tenant_id, FakeProvider(broken))
    listed = client.get("/api/v1/notices", headers=account.headers).json()["items"][0]
    draft = client.post(f"/api/v1/notices/{listed['id']}/draft-reply", headers=account.headers)
    again = client.post(
        "/api/v1/notices",
        headers=account.headers,
        json={"document_id": document_id, "language": "roman_ur"},
    )

    assert status is NoticeStatus.FAILED
    assert listed["error_code"] == "model_unavailable"
    assert draft.status_code == 409
    assert again.status_code == 202
    assert again.json()["status"] == "queued"
    assert again.json()["language"] == "roman_ur"
    assert queue.notice_calls == [(uuid.UUID(document_id), uuid.UUID(account.tenant_id))]


def test_an_upload_that_is_not_read_yet_is_refused(client: TestClient, make_account) -> None:
    account = make_account()

    response = client.post(
        "/api/v1/notices",
        headers=account.headers,
        json={"document_id": _upload(client, account)},
    )

    assert response.status_code == 409


async def test_a_viewer_can_read_but_cannot_call_draft_reply(
    client: TestClient, make_account, login_as
) -> None:
    account = make_account()
    await _process(_upload(client, account), account.tenant_id, FakeProvider(_reply))
    login = {"email": f"viewer-{uuid.uuid4().hex[:8]}@example.com", "password": "long-enough-pass"}
    client.post("/api/v1/users", headers=account.headers, json=login | {"role": "viewer"})
    access, _ = login_as(login["email"], login["password"])
    viewer = {"Authorization": f"Bearer {access}"}
    notice_id = client.get("/api/v1/notices", headers=viewer).json()["items"][0]["id"]

    read = client.get(f"/api/v1/notices/{notice_id}", headers=viewer)
    refused = client.post(f"/api/v1/notices/{notice_id}/draft-reply", headers=viewer)
    drafted = client.post(f"/api/v1/notices/{notice_id}/draft-reply", headers=account.headers)
    audit = client.get("/api/v1/audit", headers=account.headers).json()["items"]

    assert read.status_code == 200
    assert refused.status_code == 403
    assert drafted.json()["text"].startswith("DRAFT - REVIEW BEFORE SENDING")
    assert "notice.reply_drafted" in {entry["action"] for entry in audit}


async def test_another_tenant_sees_and_changes_nothing(client: TestClient, make_account) -> None:
    owner, other = make_account("Tenant A"), make_account("Tenant B")
    document_id = _upload(client, owner)
    await _process(document_id, owner.tenant_id, FakeProvider(_reply))
    notice_id = client.get("/api/v1/notices", headers=owner.headers).json()["items"][0]["id"]

    assert client.get("/api/v1/notices", headers=other.headers).json()["items"] == []
    path = f"/api/v1/notices/{notice_id}"
    assert client.get(path, headers=other.headers).status_code == 404
    assert client.post(f"{path}/draft-reply", headers=other.headers).status_code == 404
    again = client.post("/api/v1/notices", headers=other.headers, json={"document_id": document_id})
    assert again.status_code == 404
    assert await _sql(other.tenant_id, "SELECT 1 FROM pii_maps") == []
    assert await _sql(other.tenant_id, "UPDATE notices SET status = 'failed'") == 0
    assert await _sql(other.tenant_id, "DELETE FROM pii_maps") == 0
    for table, columns, values in (
        ("notices", "", ""),
        ("pii_maps", ", placeholder, value_encrypted", ", '[X_1]', 'x'"),
    ):
        with pytest.raises(DBAPIError, match="row-level security"):
            await _sql(
                other.tenant_id,
                f"INSERT INTO {table} (id, tenant_id, document_id{columns}) VALUES "  # noqa: S608
                f"('{uuid.uuid4()}', '{owner.tenant_id}', '{document_id}'{values})",
            )


async def test_list_shows_the_deadline_and_a_void_section_is_warned_about(
    client: TestClient, make_account
) -> None:
    account = make_account()
    await _process(_upload(client, account), account.tenant_id, FakeProvider(_reply))
    row = client.get("/api/v1/notices", headers=account.headers).json()["items"][0]
    url = f"/api/v1/notices/{row['id']}"

    before = client.get(url, headers=account.headers).json()
    engine = create_engine(str(get_settings().database_url), pool_size=1)
    async with create_sessionmaker(engine)() as session:
        bind_tenant(session, uuid.UUID(account.tenant_id))
        notice = await session.get(Notice, uuid.UUID(row["id"]))
        fields = notice.extracted["fields"] | {"section_invoked": ["7E"]}
        notice.extracted = notice.extracted | {"fields": fields}
        await session.commit()
    await engine.dispose()
    after = client.get(url, headers=account.headers).json()

    assert (row["notice_type"], row["deadline"]) == ("recovery", "2026-06-20")
    assert row["days_left"] == before["days_left"]
    assert before["court_rulings"] == []
    assert "struck down section 7E" in after["court_rulings"][0]["text"]
