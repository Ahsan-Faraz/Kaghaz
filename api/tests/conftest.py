"""Shared fixtures. Synthetic data only; never real PII."""

from collections.abc import Iterator

import pymupdf
import pytest
from cryptography.fernet import Fernet

from kaghaz.core.config import get_settings

BASE_ENV = {
    "KAGHAZ_ENVIRONMENT": "test",
    "KAGHAZ_DATABASE_URL": "postgresql+asyncpg://kaghaz_app:unused@localhost:1/unused",
    # Without this, a test that forgets the `stack` fixture would read the real one from .env.
    "KAGHAZ_INGEST_DATABASE_URL": "postgresql+asyncpg://kaghaz_ingest:unused@localhost:1/unused",
    "KAGHAZ_REDIS_URL": "redis://localhost:1/0",
    "KAGHAZ_JWT_SECRET": "test-secret-test-secret-test-secret-0000",
    # Generated per run: no key material in the repo (gitleaks).
    "KAGHAZ_PII_ENCRYPTION_KEYS": Fernet.generate_key().decode(),
    "KAGHAZ_LLM_PROVIDER": "fake",
    "KAGHAZ_CHAT_ENABLED": "false",  # tests bring their own small models
    "KAGHAZ_REFRESH_COOKIE_SECURE": "false",
}


@pytest.fixture(scope="session", autouse=True)
def base_env() -> Iterator[pytest.MonkeyPatch]:
    """Test settings for the whole session; integration fixtures override the store URLs."""
    with pytest.MonkeyPatch.context() as mp:
        for key, value in BASE_ENV.items():
            mp.setenv(key, value)
        get_settings.cache_clear()
        yield mp
    get_settings.cache_clear()


# ---------------------------------------------------------------- synthetic PDFs

LAW_LINES = [
    "Section 114. Return of income.",
    "(1) Subject to this Ordinance, the following persons are required to furnish a return.",
    "(a) every company;",
    "(b) every person whose taxable income exceeds the maximum amount not chargeable to tax.",
]


def build_digital_pdf(pages: int = 3) -> bytes:
    """Text-layer PDF that looks like a statute (synthetic wording)."""
    doc = pymupdf.open()
    for n in range(pages):
        page = doc.new_page()  # A4-ish default 595x842
        page.insert_text(
            (72, 72), f"Synthetic Tax Ordinance - Part {n + 1}", fontname="hebo", fontsize=14
        )
        for i, line in enumerate(LAW_LINES):
            page.insert_text((72, 110 + i * 18), line, fontname="helv", fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def build_scanned_pdf() -> bytes:
    """One page that is only an image of text (no text layer)."""
    src = pymupdf.open()
    page = src.new_page()
    for i, line in enumerate(LAW_LINES):
        page.insert_text((72, 100 + i * 24), line, fontsize=14)
    pix = page.get_pixmap(dpi=200)
    out = pymupdf.open()
    scan = out.new_page(width=page.rect.width, height=page.rect.height)
    scan.insert_image(scan.rect, stream=pix.tobytes("png"))
    data = out.tobytes()
    src.close()
    out.close()
    return data


def build_encrypted_pdf() -> bytes:
    """Password-protected PDF."""
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "secret")
    data = doc.tobytes(
        encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner-pw", user_pw="user-pw"
    )
    doc.close()
    return data


@pytest.fixture
def digital_pdf() -> bytes:
    """A 3-page digital PDF."""
    return build_digital_pdf()


@pytest.fixture
def scanned_pdf() -> bytes:
    """An image-only PDF."""
    return build_scanned_pdf()


@pytest.fixture
def encrypted_pdf() -> bytes:
    """An encrypted PDF."""
    return build_encrypted_pdf()
