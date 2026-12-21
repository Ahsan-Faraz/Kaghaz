import uuid
from pathlib import Path

import pytest

from kaghaz.storage.files import FileStore, storage_key

pytestmark = [pytest.mark.unit, pytest.mark.security]


def test_keys_are_owner_scoped_and_content_addressed() -> None:
    tenant = uuid.uuid4()

    assert storage_key(None, "a" * 64) == f"public/{'a' * 64}.pdf"
    assert storage_key(tenant, "b" * 64) == f"{tenant}/{'b' * 64}.pdf"


@pytest.mark.parametrize(
    "key", ["../x.pdf", "public/../../etc/passwd", "public/abc.pdf", "/abs.pdf"]
)
def test_malformed_or_escaping_keys_are_refused(tmp_path: Path, key: str) -> None:
    with pytest.raises(ValueError, match="invalid storage key"):
        FileStore(tmp_path).path(key)


def test_put_is_idempotent(tmp_path: Path) -> None:
    store = FileStore(tmp_path)
    key = storage_key(None, "c" * 64)
    for _ in range(2):
        src = tmp_path / "src.pdf"
        src.write_bytes(b"%PDF-1.7")
        store.put(src, key)

    assert store.path(key).read_bytes() == b"%PDF-1.7"
