import tomllib

import pytest
from pydantic import ValidationError

from kaghaz_worker.cli import Manifest

pytestmark = pytest.mark.unit

VALID = """
[[document]]
file = "income-tax-ordinance-2001.pdf"
title = "Income Tax Ordinance, 2001"
kind = "law"
source_url = "https://example.com/ito-2001.pdf"
published_at = 2001-09-13
"""


def test_valid_manifest_parses() -> None:
    manifest = Manifest.model_validate(tomllib.loads(VALID))

    assert manifest.document[0].kind == "law"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("file", "../../etc/passwd.pdf"),
        ("file", "notes.txt"),
        ("kind", "notice"),
        ("source_url", "not-a-url"),
    ],
)
def test_manifest_rejects_unsafe_or_invalid_entries(field: str, value: str) -> None:
    data = tomllib.loads(VALID)
    data["document"][0][field] = value

    with pytest.raises(ValidationError):
        Manifest.model_validate(data)


def test_repository_manifest_is_valid() -> None:
    with open("data/corpus.toml", "rb") as fh:  # noqa: PTH123
        Manifest.model_validate(tomllib.load(fh))
