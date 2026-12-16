import pytest

from kaghaz.security.passwords import hash_password, verify_password

pytestmark = [pytest.mark.unit, pytest.mark.security]


def test_hash_is_argon2id_and_verifies() -> None:
    stored = hash_password("correct-horse-battery")

    assert stored.startswith("$argon2id$")
    assert verify_password(stored, "correct-horse-battery") == (True, False)


def test_wrong_password_fails() -> None:
    assert verify_password(hash_password("correct-horse-battery"), "wrong")[0] is False


def test_missing_account_fails_without_error() -> None:
    assert verify_password(None, "anything") == (False, False)


def test_corrupt_hash_fails_closed() -> None:
    assert verify_password("not-a-hash", "anything") == (False, False)
