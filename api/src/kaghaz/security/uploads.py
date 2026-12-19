"""Upload validation: the PDF is untrusted until it passes every check here.

Checks: size cap, ``%PDF-`` magic bytes (not the filename or Content-Type), parseable,
not encrypted, page-count cap, sane page dimensions (guards render/OCR memory).
"""

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from kaghaz.core.errors import ValidationFailedError

_MAGIC = b"%PDF-"
_MIN_SIDE_PT, _MAX_SIDE_PT = 36.0, 5_000.0  # 0.5 in .. ~69 in
_UNSAFE_TITLE = re.compile(r"[\x00-\x1f\x7f<>\\/:*?\"|]+")


@dataclass(frozen=True, slots=True)
class PdfInfo:
    """Facts about a validated PDF."""

    sha256_hex: str
    size_bytes: int
    page_count: int


class HashingSizeLimiter:
    """Accumulates a SHA-256 and byte count while a stream is written; enforces a size cap."""

    def __init__(self, max_bytes: int) -> None:
        """Cap at ``max_bytes``."""
        self._max = max_bytes
        self._hash = hashlib.sha256()
        self.size = 0

    def update(self, chunk: bytes) -> None:
        """Account for one chunk.

        Raises:
            ValidationFailedError: when the cap is exceeded.
        """
        self.size += len(chunk)
        if self.size > self._max:
            raise ValidationFailedError(f"File exceeds the {self._max // 1_048_576} MB limit.")
        self._hash.update(chunk)

    @property
    def hexdigest(self) -> str:
        """SHA-256 of everything seen so far."""
        return self._hash.hexdigest()


def validate_pdf(path: Path, *, sha256_hex: str, size_bytes: int, max_pages: int) -> PdfInfo:
    """Validate a PDF already written to ``path``.

    Raises:
        ValidationFailedError: with a user-safe message on any failed check.
    """
    with path.open("rb") as fh:
        if fh.read(len(_MAGIC)) != _MAGIC:
            raise ValidationFailedError("Only PDF files are accepted.")
    try:
        # Open from bytes (size already capped): no OS file handle can outlive a parse error.
        doc = pymupdf.open(stream=path.read_bytes(), filetype="pdf")
    except (pymupdf.FileDataError, RuntimeError, ValueError) as exc:
        raise ValidationFailedError("The PDF could not be read.") from exc
    with doc:
        if doc.needs_pass or doc.is_encrypted:
            raise ValidationFailedError("Encrypted PDFs are not accepted.")
        if not 1 <= doc.page_count <= max_pages:
            raise ValidationFailedError(f"PDF must have between 1 and {max_pages} pages.")
        for index in range(doc.page_count):
            rect = doc.load_page(index).rect
            if not all(_MIN_SIDE_PT <= side <= _MAX_SIDE_PT for side in (rect.width, rect.height)):
                raise ValidationFailedError("PDF has a page with unsupported dimensions.")
        return PdfInfo(sha256_hex=sha256_hex, size_bytes=size_bytes, page_count=doc.page_count)


def safe_title(raw: str | None, fallback: str = "Untitled document") -> str:
    """Display title from user input or a filename: no paths, controls or markup characters."""
    if not raw:
        return fallback
    name = Path(raw.replace("\\", "/")).name
    stem = name[:-4] if name.lower().endswith(".pdf") else name
    cleaned = _UNSAFE_TITLE.sub(" ", unicodedata.normalize("NFKC", stem)).strip()
    return cleaned[:200] or fallback
