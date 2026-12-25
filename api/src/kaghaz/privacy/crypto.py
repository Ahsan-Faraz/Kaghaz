"""MultiFernet encryption for the reversible PII map."""

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from kaghaz.core.errors import KaghazError


class PiiCipher:
    """Encrypts the original values behind placeholders. Keys come from the settings only."""

    def __init__(self, keys: str) -> None:
        """Read comma-separated Fernet keys, newest first: new values use the first key.

        Raises:
            ValueError: If there is no key or one is not a valid Fernet key.
        """
        parsed = [key.strip() for key in keys.split(",") if key.strip()]
        if not parsed:
            raise ValueError("no PII encryption key configured")
        self._fernet = MultiFernet([Fernet(key) for key in parsed])

    def encrypt(self, value: str) -> bytes:
        """Encrypt one value."""
        return self._fernet.encrypt(value.encode())

    def decrypt(self, token: bytes) -> str:
        """Decrypt a value written with any of the configured keys.

        Raises:
            KaghazError: The key it was written with is no longer configured.
        """
        try:
            return self._fernet.decrypt(token).decode()
        except InvalidToken as error:
            raise KaghazError("Stored personal details cannot be read.") from error
