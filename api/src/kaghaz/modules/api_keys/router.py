"""API key routes, for admins."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status

from kaghaz.core.pagination import MAX_PAGE_SIZE, Page
from kaghaz.core.principal import Principal
from kaghaz.http.deps import TenantSession, require
from kaghaz.modules.api_keys import service
from kaghaz.modules.api_keys.schemas import ApiKeyCreate, ApiKeyCreated, ApiKeyRead
from kaghaz.security.permissions import Permission

router = APIRouter(prefix="/api-keys", tags=["api-keys"])
Manager = Annotated[Principal, Depends(require(Permission.API_KEYS_MANAGE))]


@router.post(
    "",
    response_model=ApiKeyCreated,
    status_code=status.HTTP_201_CREATED,
    summary="Create a key for another program",
)
async def create_key(
    data: ApiKeyCreate, session: TenantSession, principal: Manager, response: Response
) -> ApiKeyCreated:
    """The key is in this response only. It can look things up and change nothing."""
    response.headers["Cache-Control"] = "no-store"
    return await service.create(session, principal, data)


@router.get("", response_model=Page[ApiKeyRead], summary="List keys")
async def list_keys(
    session: TenantSession,
    _principal: Manager,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    cursor: UUID | None = None,
) -> Page[ApiKeyRead]:
    """Newest first, without the keys themselves."""
    return await service.list_keys(session, limit=limit, cursor=cursor)


@router.delete(
    "/{key_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke a key",
    responses={404: {"description": "Not found"}},
)
async def revoke_key(key_id: UUID, session: TenantSession, principal: Manager) -> None:
    """It stops working at once and stays in the list."""
    await service.revoke(session, principal, key_id)
