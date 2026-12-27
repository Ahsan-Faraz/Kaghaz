"""Role -> permission table. Deny by default: a permission not listed for a role is refused.

Authorisation is enforced here, in code; RLS is the second layer.
"""

from dataclasses import dataclass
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
    AGENT_RUN = "agent:run"  # each tool needs its own permission too
    API_KEYS_MANAGE = "api_keys:manage"  # a key lets data leave Kaghaz: admins only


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
            Permission.AGENT_RUN,
            Permission.CHAT_ASK,
            Permission.FEEDBACK_REPORT,
        }
    ),
    Role.VIEWER: frozenset(
        {
            Permission.TENANT_READ,
            Permission.DOCUMENTS_READ,
            Permission.NOTICES_READ,
            Permission.AGENT_RUN,
            Permission.CHAT_ASK,
            Permission.FEEDBACK_REPORT,
        }
    ),
}


class Tool(StrEnum):
    """What the agent can do."""

    SEARCH_LAW = "search_law"
    GET_SECTION = "get_section"
    COMPARE_VERSIONS = "compare_versions"
    EXTRACT_NOTICE = "extract_notice"
    CALCULATE_DEADLINE = "calculate_deadline"
    DRAFT_REPLY = "draft_reply"


@dataclass(frozen=True, slots=True)
class ToolRule:
    """What it takes to use a tool."""

    permission: Permission
    needs_approval: bool = True  # safe default: only reading tools switch it off


TOOL_RULES: dict[Tool, ToolRule] = {
    Tool.SEARCH_LAW: ToolRule(Permission.DOCUMENTS_READ, needs_approval=False),
    Tool.GET_SECTION: ToolRule(Permission.DOCUMENTS_READ, needs_approval=False),
    Tool.COMPARE_VERSIONS: ToolRule(Permission.DOCUMENTS_READ, needs_approval=False),
    Tool.EXTRACT_NOTICE: ToolRule(Permission.NOTICES_READ, needs_approval=False),
    Tool.CALCULATE_DEADLINE: ToolRule(Permission.AGENT_RUN, needs_approval=False),
    Tool.DRAFT_REPLY: ToolRule(Permission.NOTICES_WRITE),
}


def tool_rule(role: Role, tool: Tool) -> ToolRule | None:
    """The rule for a tool, or ``None`` if this role may not use it. The prompt has no say."""
    rule = TOOL_RULES.get(tool)
    if rule is None or rule.permission not in ROLE_PERMISSIONS.get(role, frozenset()):
        return None
    return rule


def has_permission(principal: Principal, permission: Permission) -> bool:
    """Whether the principal's role grants the permission."""
    return permission in ROLE_PERMISSIONS.get(principal.role, frozenset())


def ensure_permission(principal: Principal, permission: Permission) -> None:
    """Raise :class:`ForbiddenError` unless the principal holds the permission."""
    if not has_permission(principal, permission):
        raise ForbiddenError
