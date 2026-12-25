import uuid

import pytest

from kaghaz.core.enums import Role
from kaghaz.core.errors import ForbiddenError
from kaghaz.core.principal import Principal
from kaghaz.core.types import TenantId, UserId
from kaghaz.security.permissions import ROLE_PERMISSIONS, Permission, ensure_permission

pytestmark = [pytest.mark.unit, pytest.mark.security]


def _principal(role: Role) -> Principal:
    return Principal(UserId(uuid.uuid4()), TenantId(uuid.uuid4()), role)


def test_every_role_has_an_explicit_entry() -> None:
    assert set(ROLE_PERMISSIONS) == set(Role)


@pytest.mark.parametrize(
    ("role", "permission", "allowed"),
    [
        (Role.ADMIN, Permission.USERS_WRITE, True),
        (Role.ADMIN, Permission.AUDIT_READ, True),
        (Role.CONSULTANT, Permission.USERS_READ, True),
        (Role.CONSULTANT, Permission.USERS_WRITE, False),
        (Role.CONSULTANT, Permission.AUDIT_READ, False),
        (Role.VIEWER, Permission.TENANT_READ, True),
        (Role.VIEWER, Permission.CHAT_ASK, True),
        (Role.CONSULTANT, Permission.CHAT_ASK, True),
        (Role.VIEWER, Permission.USERS_READ, False),
        (Role.VIEWER, Permission.NOTICES_READ, True),
        (Role.VIEWER, Permission.DOCUMENTS_REVIEW, False),
        (Role.CONSULTANT, Permission.DOCUMENTS_REVIEW, False),
        (Role.ADMIN, Permission.DOCUMENTS_REVIEW, True),
        (Role.VIEWER, Permission.NOTICES_WRITE, False),
        (Role.CONSULTANT, Permission.NOTICES_WRITE, True),
    ],
)
def test_permission_matrix(role: Role, permission: Permission, allowed: bool) -> None:
    if allowed:
        ensure_permission(_principal(role), permission)
    else:
        with pytest.raises(ForbiddenError):
            ensure_permission(_principal(role), permission)
