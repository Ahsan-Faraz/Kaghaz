"""The test suite must never reach the databases configured in a developer's .env."""

import pytest

from tests.conftest import BASE_ENV

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("name", ["DATABASE_URL", "INGEST_DATABASE_URL", "REDIS_URL"])
def test_default_store_addresses_lead_nowhere(name: str) -> None:
    assert (
        "@localhost:1/" in BASE_ENV[f"KAGHAZ_{name}"]
        or "//localhost:1/" in BASE_ENV[f"KAGHAZ_{name}"]
    )
