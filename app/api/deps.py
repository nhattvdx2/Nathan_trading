"""Depends dùng chung: kết nối DB, locale, múi giờ, và RequestContext đã xác
thực. Một kết nối cho một request — mở lúc vào, đóng lúc ra, dù thành công
hay lỗi. Xem docs/nen-tang-du-lieu.html § kết nối.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterator
from zoneinfo import ZoneInfo

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings
from app.core.errors import AppError
from app.core.i18n import pick_locale, pick_timezone
from app.core.ratelimit import RateLimiter
from app.core.request_ctx import current_request_id
from app.core.security import utcnow
from app.db.connection import connect
from app.repositories import user_repo


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_limiter(request: Request) -> RateLimiter:
    return request.app.state.limiter


def get_providers(request: Request):
    return request.app.state.providers


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    conn = connect(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


@dataclass(frozen=True)
class PublicContext:
    """Đủ cho endpoint không cần đăng nhập: /auth/login, /auth/refresh,
    /auth/logout, /health."""

    db: sqlite3.Connection
    locale: str
    tz: ZoneInfo
    request_id: str
    now: datetime


def get_public_context(
    db: sqlite3.Connection = Depends(get_db),
    accept_language: str | None = Header(default=None),
    x_timezone: str | None = Header(default=None),
) -> PublicContext:
    return PublicContext(
        db=db,
        locale=pick_locale(accept_language),
        tz=pick_timezone(x_timezone),
        request_id=current_request_id(),
        now=utcnow(),
    )


@dataclass(frozen=True)
class RequestContext:
    """Năm giá trị mà gần như mọi service cần. `now` cố định trong suốt một
    request để mọi mốc thời gian ghi ra trong cùng một thao tác trùng khớp
    nhau. `account_id` đứng trước mọi tham số khác ở tầng repository — chữ ký
    hàm ép người viết phải nghĩ tới việc lọc theo tài khoản."""

    db: sqlite3.Connection
    user_id: str
    account_id: str
    locale: str
    tz: ZoneInfo
    request_id: str
    now: datetime


bearer_scheme = HTTPBearer(
    auto_error=False,
    description="Dán access token nhận được từ /auth/login hoặc /auth/refresh.",
)


def get_context(
    public: PublicContext = Depends(get_public_context),
    settings: Settings = Depends(get_settings),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> RequestContext:
    if credentials is None or not credentials.credentials:
        raise AppError("token_missing", 401, message="missing bearer token")

    token = credentials.credentials
    from app.services.auth_service import decode_or_raise

    payload = decode_or_raise(token, secret=settings.jwt_secret)
    user_id = str(payload.get("sub", ""))
    account_id = str(payload.get("act", ""))
    if not user_id or not account_id:
        raise AppError("token_invalid", 401, message="token missing sub/act claims")

    user_row = user_repo.get_by_id(public.db, user_id)
    if user_row is None or user_row["disabled_at"]:
        raise AppError("account_disabled", 403, message=f"user {user_id} disabled or missing")

    return RequestContext(
        db=public.db,
        user_id=user_id,
        account_id=account_id,
        locale=public.locale,
        tz=public.tz,
        request_id=public.request_id,
        now=public.now,
    )
