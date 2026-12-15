"""Auth routes. The refresh token only ever travels in an HttpOnly, SameSite=Strict cookie."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Response, status

from kaghaz.core.config import Settings
from kaghaz.http.deps import ClientIp, PublicSession, RateLimiterDep, SettingsDep
from kaghaz.modules.auth import service
from kaghaz.modules.auth.schemas import (
    LoginRequest,
    RegisterRequest,
    RegisterResponse,
    TokenResponse,
)

REFRESH_COOKIE = "kaghaz_refresh"
_COOKIE_PATH = "/api/v1/auth"

router = APIRouter(prefix="/auth", tags=["auth"])
RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE)]


def _set_refresh_cookie(response: Response, settings: Settings, token: str) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=settings.refresh_token_days * 86_400,
        path=_COOKIE_PATH,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite="strict",
    )


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register an organisation and its first admin",
)
async def register(
    *,
    data: RegisterRequest,
    session: PublicSession,
    settings: SettingsDep,
    limiter: RateLimiterDep,
    ip: ClientIp,
) -> RegisterResponse:
    """Creates a tenant; the caller becomes its admin."""
    user = await service.register(session, settings, limiter, ip=ip, data=data)
    return RegisterResponse(user=user)


@router.post("/login", response_model=TokenResponse, summary="Log in")
async def login(
    *,
    data: LoginRequest,
    response: Response,
    session: PublicSession,
    settings: SettingsDep,
    limiter: RateLimiterDep,
    ip: ClientIp,
) -> TokenResponse:
    """Returns an access token and sets the refresh cookie."""
    tokens = await service.login(session, settings, limiter, ip=ip, data=data)
    _set_refresh_cookie(response, settings, tokens.refresh_token)
    return TokenResponse(access_token=tokens.access_token, expires_in=tokens.expires_in)


@router.post("/refresh", response_model=TokenResponse, summary="Rotate the refresh token")
async def refresh(
    *,
    response: Response,
    session: PublicSession,
    settings: SettingsDep,
    limiter: RateLimiterDep,
    ip: ClientIp,
    refresh_token: RefreshCookie = None,
) -> TokenResponse:
    """Exchanges the refresh cookie for a new access token and a new refresh cookie."""
    tokens = await service.refresh(session, settings, limiter, ip=ip, raw_token=refresh_token)
    _set_refresh_cookie(response, settings, tokens.refresh_token)
    return TokenResponse(access_token=tokens.access_token, expires_in=tokens.expires_in)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Log out")
async def logout(
    response: Response, session: PublicSession, refresh_token: RefreshCookie = None
) -> None:
    """Revokes the refresh-token family and clears the cookie."""
    await service.logout(session, raw_token=refresh_token)
    response.delete_cookie(REFRESH_COOKIE, path=_COOKIE_PATH)
