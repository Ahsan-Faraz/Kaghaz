"""Role -> permission table. Deny by default: a permission not listed for a role is refused.

Authorisation is enforced here, in code; RLS is the second layer.
"""

from enum import StrEnum

from kaghaz.core.enums import Role
from kaghaz.core.errors import ForbiddenError
from kaghaz.core.principal import Principal


class Permission(StrEnum):
    """Things a principal may do inside its tenant."""

    TENANT_READ = "tenant:read"
    USERS_READ = "users:read"
    USERS_WRITE = "users:write"
    AUDIT_READ = "audit:read"
    DOCUMENTS_READ = "documents:read"
    DOCUMENTS_WRITE = "documents:write"
    DOCUMENTS_REVIEW = "documents:review"  # release or reject a held upload
    CHAT_ASK = "chat:ask"
    FEEDBACK_REPORT = "feedback:report"
    FEEDBACK_REVIEW = "feedback:review"
    NOTICES_READ = "notices:read"
    NOTICES_WRITE = "notices:write"  # read again, draft a reply


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.ADMIN: frozenset(Permission),
    Role.CONSULTANT: frozenset(
        {
            Permission.TENANT_READ,
            Permission.USERS_READ,
            Permission.DOCUMENTS_READ,
            Permission.DOCUMENTS_WRITE,
            Permission.NOTICES_READ,
            Permission.NOTICES_WRITE,
            Permission.CHAT_ASK,
            Permission.FEEDBACK_REPORT,
        }
    ),
    Role.VIEWER: frozenset(
        {
            Permission.TENANT_READ,
            Permission.DOCUMENTS_READ,
            Permission.NOTICES_READ,
            Permission.CHAT_ASK,
            Permission.FEEDBACK_REPORT,
        }
    ),
}


def has_permission(principal: Principal, permission: Permission) -> bool:
    """Whether the principal's role grants the permission."""
    return permission in ROLE_PERMISSIONS.get(principal.role, frozenset())


def ensure_permission(principal: Principal, permission: Permission) -> None:
    """Raise :class:`ForbiddenError` unless the principal holds the permission."""
    if not has_permission(principal, permission):
        raise ForbiddenError
