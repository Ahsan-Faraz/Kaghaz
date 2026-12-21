from pathlib import Path

import pytest

from kaghaz.core.errors import ValidationFailedError
from kaghaz.security.uploads import HashingSizeLimiter, safe_title, validate_pdf

pytestmark = [pytest.mark.unit, pytest.mark.security]


def _write(tmp_path: Path, data: bytes) -> Path:
    path = tmp_path / "upload.bin"
    path.write_bytes(data)
    return path


def test_valid_pdf_reports_page_count(tmp_path: Path, digital_pdf: bytes) -> None:
    info = validate_pdf(_write(tmp_path, digital_pdf), sha256_hex="x", size_bytes=1, max_pages=10)

    assert info.page_count == 3


@pytest.mark.parametrize(
    "data",
    [b"MZ\x90\x00 not a pdf", b"<html><script>alert(1)</script>", b"%PDX-1.7 almost"],
    ids=["exe", "html", "bad-magic"],
)
def test_non_pdf_bytes_are_rejected_by_magic(tmp_path: Path, data: bytes) -> None:
    with pytest.raises(ValidationFailedError, match="Only PDF"):
        validate_pdf(_write(tmp_path, data), sha256_hex="x", size_bytes=1, max_pages=10)


def test_truncated_pdf_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValidationFailedError):
        validate_pdf(
            _write(tmp_path, b"%PDF-1.7\n1 0 obj <<"), sha256_hex="x", size_bytes=1, max_pages=10
        )


def test_encrypted_pdf_is_rejected(tmp_path: Path, encrypted_pdf: bytes) -> None:
    with pytest.raises(ValidationFailedError, match="Encrypted"):
        validate_pdf(_write(tmp_path, encrypted_pdf), sha256_hex="x", size_bytes=1, max_pages=10)


def test_page_cap_is_enforced(tmp_path: Path, digital_pdf: bytes) -> None:
    with pytest.raises(ValidationFailedError, match="between 1 and 2"):
        validate_pdf(_write(tmp_path, digital_pdf), sha256_hex="x", size_bytes=1, max_pages=2)


def test_size_limiter_hashes_and_caps() -> None:
    limiter = HashingSizeLimiter(max_bytes=10)
    limiter.update(b"12345")

    with pytest.raises(ValidationFailedError):
        limiter.update(b"678901")
    assert limiter.size == 11


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("../../etc/passwd", "passwd"),
        ("C:\\Users\\x\\notice.pdf", "notice"),
        ("<script>notice</script>.pdf", "script"),  # "/" splits it like a path
        ("", "Untitled document"),
        ("\x00\x01", "Untitled document"),
    ],
)
def test_safe_title_strips_paths_and_markup(raw: str, expected: str) -> None:
    assert safe_title(raw) == expected
