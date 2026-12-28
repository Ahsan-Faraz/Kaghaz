"""User routes."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from kaghaz.core.pagination import MAX_PAGE_SIZE, Page
from kaghaz.core.principal import Principal
from kaghaz.http.deps import PrincipalDep, TenantSession, require
from kaghaz.modules.users import service
from kaghaz.modules.users.schemas import UserCreate, UserRead, UserUpdate
from kaghaz.security.permissions import Permission

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserRead, summary="Current user")
async def get_me(session: TenantSession, principal: PrincipalDep) -> UserRead:
    """The authenticated user."""
    return await service.get_me(session, principal)


@router.get("", response_model=Page[UserRead], summary="List users in my tenant")
async def list_users(
    session: TenantSession,
    _principal: Annotated[Principal, Depends(require(Permission.USERS_READ))],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    cursor: UUID | None = None,
) -> Page[UserRead]:
    """Cursor-paginated, newest first."""
    return await service.list_users(session, limit=limit, cursor=cursor)


@router.post(
    "", response_model=UserRead, status_code=status.HTTP_201_CREATED, summary="Create a user"
)
async def create_user(
    data: UserCreate,
    session: TenantSession,
    principal: Annotated[Principal, Depends(require(Permission.USERS_WRITE))],
) -> UserRead:
    """Admins add users to their own tenant."""
    return await service.create_user(session, principal, data)


@router.patch(
    "/{user_id}",
    response_model=UserRead,
    summary="Change a role, or turn an account off or on",
    responses={404: {"description": "Not found"}, 409: {"description": "Your own account"}},
)
async def update_user(
    user_id: UUID,
    data: UserUpdate,
    session: TenantSession,
    principal: Annotated[Principal, Depends(require(Permission.USERS_WRITE))],
) -> UserRead:
    """Takes effect at the person's next request for a token, within 15 minutes."""
    return await service.update_user(session, principal, user_id, data)
