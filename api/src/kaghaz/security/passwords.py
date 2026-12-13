"""Argon2id password hashing (RFC 9106 low-memory profile via argon2-cffi defaults).

Hashing costs ~64 MiB and tens of ms of CPU, so the async helpers run it in a worker thread
behind a small limiter: the event loop never blocks and memory stays bounded under load.
"""

from functools import partial

import anyio
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

_hasher = PasswordHasher()
_limiter = anyio.CapacityLimiter(4)
# Verified against when the user does not exist, so timing doesn't reveal which emails exist.
_DUMMY_HASH = _hasher.hash("kaghaz-timing-equaliser-not-a-real-password")


def hash_password(password: str) -> str:
    """Return an Argon2id hash (sync; prefer :func:`hash_password_async` in request paths)."""
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> tuple[bool, bool]:
    """Check a password in constant-ish time.

    Args:
        password_hash: Stored hash, or None if the account does not exist.
        password: Candidate password.

    Returns:
        ``(is_valid, needs_rehash)``. ``needs_rehash`` is only meaningful when valid.
    """
    try:
        _hasher.verify(password_hash or _DUMMY_HASH, password)
    except VerificationError, InvalidHashError:
        return False, False
    if password_hash is None:
        return False, False
    return True, _hasher.check_needs_rehash(password_hash)


async def hash_password_async(password: str) -> str:
    """Hash off the event loop."""
    return await anyio.to_thread.run_sync(partial(hash_password, password), limiter=_limiter)


async def verify_password_async(password_hash: str | None, password: str) -> tuple[bool, bool]:
    """Verify off the event loop. See :func:`verify_password`."""
    return await anyio.to_thread.run_sync(
        partial(verify_password, password_hash, password), limiter=_limiter
    )
