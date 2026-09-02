"""docs/api-auth.html — bốn endpoint, không qua get_context (ba cái đầu công
khai, đổi mật khẩu tự kiểm token riêng vì nó cũng cần refresh cookie)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import PublicContext, get_context, get_limiter, get_public_context, get_settings
from app.api.deps import RequestContext
from app.config import Settings
from app.core.ratelimit import RateLimiter
from app.schemas.auth import ChangePasswordIn, LoginIn, SelectAccountIn, SessionOut
from app.services import auth_service, settings_service

router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE_NAME = "refreshToken"
COOKIE_PATH = "/api/v1/auth"


def _set_refresh_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="strict",
        secure=settings.cookie_secure,
        path=COOKIE_PATH,
        max_age=settings.refresh_token_ttl,
    )


def _clear_refresh_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(key=COOKIE_NAME, path=COOKIE_PATH, samesite="strict", secure=settings.cookie_secure)


def _session_body(result: auth_service.LoginResult) -> dict:
    return {
        "accessToken": result.access_token,
        "expiresIn": result.expires_in,
        "user": {
            "id": result.user["id"],
            "email": result.user["email"],
            "displayName": result.user["display_name"],
            "isDemo": bool(result.user["is_demo"]),
        },
        "account": {
            "id": result.account["id"],
            "name": result.account["name"],
            "baseCurrency": result.account["base_currency"],
        },
        "settings": settings_service.to_api_shape(result.settings),
    }


@router.post("/login", response_model=SessionOut, status_code=200)
def login(
    body: LoginIn,
    request: Request,
    response: Response,
    ctx: PublicContext = Depends(get_public_context),
    settings: Settings = Depends(get_settings),
    limiter: RateLimiter = Depends(get_limiter),
) -> dict:
    client_ip = request.client.host if request.client else "unknown"
    result = auth_service.login(
        ctx.db, settings, limiter,
        email=body.email, password=body.password, now=ctx.now,
        rate_key=f"{body.email.lower()}:{client_ip}",
        user_agent=request.headers.get("User-Agent"),
    )
    _set_refresh_cookie(response, result.refresh_token, settings)
    return _session_body(result)


@router.post("/refresh", response_model=SessionOut, status_code=200)
def refresh(
    request: Request,
    response: Response,
    ctx: PublicContext = Depends(get_public_context),
    settings: Settings = Depends(get_settings),
) -> dict:
    token = request.cookies.get(COOKIE_NAME)
    result = auth_service.refresh(
        ctx.db, settings, refresh_token=token, now=ctx.now, user_agent=request.headers.get("User-Agent")
    )
    _set_refresh_cookie(response, result.refresh_token, settings)
    return _session_body(result)


@router.post("/logout", status_code=204, response_model=None)
def logout(
    request: Request,
    response: Response,
    ctx: PublicContext = Depends(get_public_context),
    settings: Settings = Depends(get_settings),
) -> None:
    token = request.cookies.get(COOKIE_NAME)
    auth_service.logout(ctx.db, refresh_token=token, now=ctx.now)
    _clear_refresh_cookie(response, settings)


@router.post("/select-account", response_model=SessionOut, status_code=200)
def select_account(
    body: SelectAccountIn,
    request: Request,
    response: Response,
    ctx: RequestContext = Depends(get_context),
    settings: Settings = Depends(get_settings),
) -> dict:
    result = auth_service.select_account(
        ctx.db, settings,
        user_id=ctx.user_id, account_id=body.account_id,
        refresh_token=request.cookies.get(COOKIE_NAME),
        now=ctx.now, user_agent=request.headers.get("User-Agent"),
    )
    _set_refresh_cookie(response, result.refresh_token, settings)
    return _session_body(result)


@router.post("/change-password", status_code=204, response_model=None)
def change_password(
    body: ChangePasswordIn,
    request: Request,
    response: Response,
    ctx: RequestContext = Depends(get_context),
    settings: Settings = Depends(get_settings),
    limiter: RateLimiter = Depends(get_limiter),
) -> None:
    new_refresh_token = auth_service.change_password(
        ctx.db, settings, limiter,
        user_id=ctx.user_id, current_password=body.current_password, new_password=body.new_password,
        now=ctx.now, user_agent=request.headers.get("User-Agent"),
    )
    _set_refresh_cookie(response, new_refresh_token, settings)
