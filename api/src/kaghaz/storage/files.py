"""Local file store. Keys are generated internally (owner/sha256.pdf), never taken from users.

Files live outside any served path; the API streams them only after an RLS-checked lookup.
"""

import re
import shutil
import tempfile
from pathlib import Path
from uuid import UUID

_KEY_RE = re.compile(r"^(public|[0-9a-f-]{36})/[0-9a-f]{64}\.pdf$")


def storage_key(tenant_id: UUID | None, sha256_hex: str) -> str:
    """Deterministic key: identical bytes from the same owner map to the same file."""
    owner = "public" if tenant_id is None else str(tenant_id)
    return f"{owner}/{sha256_hex}.pdf"


class FileStore:
    """Content-addressed PDF storage on a local directory (a Docker volume in deployment)."""

    def __init__(self, root: str | Path) -> None:
        """Use ``root`` as the storage directory (created if missing)."""
        self._root = Path(root).resolve()
        (self._root / "tmp").mkdir(parents=True, exist_ok=True)

    def temp_file(self) -> tempfile._TemporaryFileWrapper[bytes]:
        """A temp file on the same filesystem, so :meth:`put` can move it atomically."""
        return tempfile.NamedTemporaryFile(
            dir=self._root / "tmp", suffix=".part", delete=False
        )  # reason: caller owns lifetime

    def put(self, source: Path, key: str) -> None:
        """Move ``source`` into place under ``key`` (no-op if the content already exists)."""
        target = self.path(key)
        if target.exists():
            source.unlink(missing_ok=True)
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(source, target)

    def path(self, key: str) -> Path:
        """Absolute path for a key.

        Raises:
            ValueError: if the key is malformed or escapes the root.
        """
        if not _KEY_RE.fullmatch(key):
            raise ValueError("invalid storage key")
        resolved = (self._root / key).resolve()
        if not resolved.is_relative_to(self._root):
            raise ValueError("invalid storage key")
        return resolved
