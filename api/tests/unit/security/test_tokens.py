import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from kaghaz.core.enums import Role
from kaghaz.core.errors import UnauthenticatedError
from kaghaz.core.principal import Principal
from kaghaz.core.types import TenantId, UserId
from kaghaz.security.tokens import (
    JwtConfig,
    create_access_token,
    decode_access_token,
    hash_refresh_token,
    new_refresh_token,
)

pytestmark = [pytest.mark.unit, pytest.mark.security]

CONFIG = JwtConfig(
    secret="s" * 40, issuer="kaghaz", audience="kaghaz-api", ttl=timedelta(minutes=15)
)
PRINCIPAL = Principal(UserId(uuid.uuid4()), TenantId(uuid.uuid4()), Role.CONSULTANT)


def test_access_token_round_trips() -> None:
    assert decode_access_token(create_access_token(PRINCIPAL, CONFIG), CONFIG) == PRINCIPAL


def test_expired_token_is_rejected() -> None:
    token = create_access_token(PRINCIPAL, CONFIG, now=datetime.now(UTC) - timedelta(hours=1))

    with pytest.raises(UnauthenticatedError):
        decode_access_token(token, CONFIG)


@pytest.mark.parametrize(
    "other",
    [
        JwtConfig(secret="t" * 40, issuer="kaghaz", audience="kaghaz-api", ttl=CONFIG.ttl),
        JwtConfig(secret=CONFIG.secret, issuer="evil", audience="kaghaz-api", ttl=CONFIG.ttl),
        JwtConfig(secret=CONFIG.secret, issuer="kaghaz", audience="other", ttl=CONFIG.ttl),
    ],
    ids=["wrong-secret", "wrong-issuer", "wrong-audience"],
)
def test_token_from_other_config_is_rejected(other: JwtConfig) -> None:
    with pytest.raises(UnauthenticatedError):
        decode_access_token(create_access_token(PRINCIPAL, other), CONFIG)


def test_alg_none_token_is_rejected() -> None:
    claims = jwt.decode(create_access_token(PRINCIPAL, CONFIG), options={"verify_signature": False})

    with pytest.raises(UnauthenticatedError):
        decode_access_token(jwt.encode(claims, key=None, algorithm="none"), CONFIG)


def test_unknown_role_claim_is_rejected() -> None:
    claims = jwt.decode(create_access_token(PRINCIPAL, CONFIG), options={"verify_signature": False})
    token = jwt.encode(claims | {"role": "superuser"}, CONFIG.secret, algorithm="HS256")

    with pytest.raises(UnauthenticatedError):
        decode_access_token(token, CONFIG)


def test_refresh_tokens_are_random_and_stored_hashed() -> None:
    raw_a, digest_a = new_refresh_token()
    raw_b, _ = new_refresh_token()

    assert raw_a != raw_b
    assert len(digest_a) == 32
    assert hash_refresh_token(raw_a) == digest_a
