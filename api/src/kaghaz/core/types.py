"""Domain value types.

NewTypes stop a user id being passed where a tenant id is expected.
"""

from typing import NewType
from uuid import UUID

TenantId = NewType("TenantId", UUID)
UserId = NewType("UserId", UUID)
