"""The authenticated caller, derived from a verified access token."""

from dataclasses import dataclass

from kaghaz.core.enums import Role
from kaghaz.core.types import TenantId, UserId


@dataclass(frozen=True, slots=True)
class Principal:
    """Who is calling and on behalf of which tenant."""

    user_id: UserId
    tenant_id: TenantId
    role: Role
