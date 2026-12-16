import pytest

from kaghaz.core.logging import redact


@pytest.mark.unit
def test_redact_masks_synthetic_cnic_and_secret_keys() -> None:
    event = {"event": "user 12345-1234567-1 logged in", "password": "hunter2"}

    result = redact(None, "info", event)

    assert result["event"] == "user [CNIC] logged in"
    assert result["password"] == "[REDACTED]"
