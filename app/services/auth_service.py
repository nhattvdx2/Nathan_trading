"""Xác thực và phiên — docs/api-auth.html.

Nguyên tắc chống dò tài khoản: một mã lỗi cho "email không tồn tại" và "mật
khẩu sai"; băm giả khi không tìm thấy người dùng; kiểm account_disabled SAU khi
mật khẩu đúng, không phải trước.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.config import Settings
from app.core.errors import AppError
from app.core.i18n import iso_utc, parse_iso
from app.core.ratelimit import LOGIN_LIMIT, LOGIN_WINDOW, RateLimiter
from app.core.security import (
    TokenExpired,
    TokenInvalid,
    create_access_token,
    decode_access_token,
    hash_password,
    hash_refresh_token,
    new_id,
    new_refresh_token,
    verify_password,
    waste_time_like_a_verify,
)
from app.db.connection import transaction
from app.repositories import user_repo


@dataclass(frozen=True)
class LoginResult:
    access_token: str
    expires_in: int
    refresh_token: str
    user: sqlite3.Row
    account: sqlite3.Row
    settings: dict


def _issue_session(
    conn: sqlite3.Connection,
    settings: Settings,
    user_row: sqlite3.Row,
    account_id: str,
    now: datetime,
    *,
    user_agent: str | None,
) -> tuple[str, int, str]:
    access_token, expires_in = create_access_token(
        secret=settings.jwt_secret,
        user_id=user_row["id"],
        account_id=account_id,
        ttl_seconds=settings.access_token_ttl,
        now=now,
    )
    refresh_token = new_refresh_token()
    expires_at = iso_utc(now + timedelta(seconds=settings.refresh_token_ttl))
    user_repo.insert_refresh_token(
        conn,
        token_id=new_id(),
        user_id=user_row["id"],
        token_hash=hash_refresh_token(refresh_token),
        expires_at=expires_at,
        user_agent=user_agent,
        now=iso_utc(now),
    )
    return access_token, expires_in, refresh_token


def _load_session_settings(conn: sqlite3.Connection, user_id: str) -> dict:
    # Import tại chỗ dùng để tránh vòng import: settings_service không đụng
    # tới auth_service, nhưng auth_service cần nó lúc đăng nhập/làm mới.
    from app.services.settings_service import get_all as get_settings

    return get_settings(conn, user_id)


def login(
    conn: sqlite3.Connection,
    settings: Settings,
    limiter: RateLimiter,
    *,
    email: str,
    password: str,
    now: datetime,
    rate_key: str,
    user_agent: str | None,
) -> LoginResult:
    wait = limiter.check(rate_key, limit=LOGIN_LIMIT, window_seconds=LOGIN_WINDOW, now=now.timestamp())
    if wait:
        raise AppError(
            "too_many_attempts",
            429,
            message=f"login rate limit hit for {rate_key}",
            params={"retryAfter": wait},
        )

    user_row = user_repo.get_by_email(conn, email)
    if user_row is None:
        waste_time_like_a_verify()
        limiter.hit(rate_key, window_seconds=LOGIN_WINDOW, now=now.timestamp())
        raise AppError("invalid_credentials", 401, message="no user with this email")

    if not verify_password(user_row["password_hash"], password):
        limiter.hit(rate_key, window_seconds=LOGIN_WINDOW, now=now.timestamp())
        raise AppError("invalid_credentials", 401, message="password mismatch")

    if user_row["disabled_at"]:
        raise AppError("account_disabled", 403, message=f"user {user_row['id']} is disabled")

    account_id = user_repo.resolve_active_account_id(conn, user_row["id"])
    if account_id is None:
        raise AppError("internal_error", 500, message=f"user {user_row['id']} has no account")
    account_row = user_repo.get_account(conn, account_id)

    access_token, expires_in, refresh_token = _issue_session(
        conn, settings, user_row, account_id, now, user_agent=user_agent
    )
    limiter.clear(rate_key)

    return LoginResult(
        access_token=access_token,
        expires_in=expires_in,
        refresh_token=refresh_token,
        user=user_row,
        account=account_row,
        settings=_load_session_settings(conn, user_row["id"]),
    )


def refresh(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    refresh_token: str | None,
    now: datetime,
    user_agent: str | None,
) -> LoginResult:
    if not refresh_token:
        raise AppError("refresh_expired", 401, message="no refresh cookie")

    token_hash = hash_refresh_token(refresh_token)
    row = user_repo.get_refresh_token(conn, token_hash)
    if row is None:
        raise AppError("refresh_expired", 401, message="refresh token not found")

    if row["revoked_at"] is not None:
        # Token đã xoay vòng mà xuất hiện lần nữa: đánh cắp hoặc lỗi đua ở
        # client. Xử lý theo kịch bản xấu — thu hồi mọi phiên.
        with transaction(conn):
            user_repo.revoke_all_refresh_tokens(conn, row["user_id"], iso_utc(now))
        raise AppError("refresh_reused", 401, message=f"refresh token {row['id']} reused")

    if parse_iso(row["expires_at"]) <= now:
        raise AppError("refresh_expired", 401, message="refresh token expired")

    user_row = user_repo.get_by_id(conn, row["user_id"])
    if user_row is None:
        raise AppError("refresh_expired", 401, message="user no longer exists")
    if user_row["disabled_at"]:
        raise AppError("account_disabled", 403, message=f"user {user_row['id']} is disabled")

    account_id = user_repo.resolve_active_account_id(conn, user_row["id"])
    account_row = user_repo.get_account(conn, account_id) if account_id else None
    # Xoay vòng: thu hồi hàng cũ và cấp hàng mới trong một transaction — nửa
    # vời ở đây nghĩa là một refresh token còn sống ở cả hai dạng cũ và mới.
    with transaction(conn):
        user_repo.revoke_refresh_token(conn, row["id"], iso_utc(now))
        access_token, expires_in, new_refresh = _issue_session(
            conn, settings, user_row, account_id or "", now, user_agent=user_agent
        )

    return LoginResult(
        access_token=access_token,
        expires_in=expires_in,
        refresh_token=new_refresh,
        user=user_row,
        account=account_row,
        settings=_load_session_settings(conn, user_row["id"]),
    )


def select_account(
    conn: sqlite3.Connection,
    settings: Settings,
    *,
    user_id: str,
    account_id: str,
    refresh_token: str | None,
    now: datetime,
    user_agent: str | None,
) -> LoginResult:
    """Đổi tài khoản đang hoạt động — cấp lại token thay vì bắt đăng nhập lại.

    Dùng `get_for_user` để kiểm sở hữu: 404 dùng chung cho "account không tồn
    tại" lẫn "account của người khác", không cho dò ID qua mã lỗi khác nhau."""
    from app.repositories import account_repo

    account_row = account_repo.get_for_user(conn, user_id, account_id)
    if account_row is None:
        raise AppError("account_not_found", 404, message=f"account {account_id} not found")

    user_row = user_repo.get_by_id(conn, user_id)
    if user_row is None or user_row["disabled_at"]:
        raise AppError("account_disabled", 403, message=f"user {user_id} disabled or missing")

    with transaction(conn):
        user_repo.set_active_account_id(conn, user_id, account_id, iso_utc(now))
        # Xoay vòng như refresh(): thu hồi cookie hiện tại nếu còn hợp lệ, cấp
        # cặp token mới. Không có/không hợp lệ thì bỏ qua — request này đã tự
        # xác thực bằng access token, cookie chỉ là phần thưởng.
        if refresh_token:
            current = user_repo.get_refresh_token(conn, hash_refresh_token(refresh_token))
            if current is not None and current["user_id"] == user_id and current["revoked_at"] is None:
                user_repo.revoke_refresh_token(conn, current["id"], iso_utc(now))
        access_token, expires_in, new_refresh_token = _issue_session(
            conn, settings, user_row, account_id, now, user_agent=user_agent
        )

    return LoginResult(
        access_token=access_token,
        expires_in=expires_in,
        refresh_token=new_refresh_token,
        user=user_row,
        account=account_row,
        settings=_load_session_settings(conn, user_id),
    )


def logout(conn: sqlite3.Connection, *, refresh_token: str | None, now: datetime) -> None:
    """Không bao giờ báo lỗi. Có cookie thì thu hồi đúng một phiên; không có
    hoặc sai thì không làm gì — kết quả cuối cùng vẫn đúng ý người dùng."""
    if not refresh_token:
        return
    row = user_repo.get_refresh_token(conn, hash_refresh_token(refresh_token))
    if row is not None and row["revoked_at"] is None:
        user_repo.revoke_refresh_token(conn, row["id"], iso_utc(now))


def change_password(
    conn: sqlite3.Connection,
    settings: Settings,
    limiter: RateLimiter,
    *,
    user_id: str,
    current_password: str,
    new_password: str,
    now: datetime,
    user_agent: str | None,
) -> str:
    """Trả về refresh token mới cho phiên hiện tại."""
    rate_key = f"change-password:{user_id}"
    wait = limiter.check(rate_key, limit=LOGIN_LIMIT, window_seconds=LOGIN_WINDOW, now=now.timestamp())
    if wait:
        raise AppError(
            "too_many_attempts",
            429,
            message=f"change-password rate limit hit for {user_id}",
            params={"retryAfter": wait},
        )

    user_row = user_repo.get_by_id(conn, user_id)
    if user_row is None:
        raise AppError("account_disabled", 403, message="user missing")

    if not verify_password(user_row["password_hash"], current_password):
        limiter.hit(rate_key, window_seconds=LOGIN_WINDOW, now=now.timestamp())
        raise AppError(
            "wrong_current_password",
            401,
            field="currentPassword",
            message=f"wrong current password for {user_id}",
        )

    min_length = 8
    if len(new_password) < min_length:
        raise AppError(
            "weak_password",
            422,
            field="newPassword",
            message="new password too short",
            params={"min": min_length},
        )

    if verify_password(user_row["password_hash"], new_password):
        raise AppError(
            "password_reused",
            422,
            field="newPassword",
            message="new password equals current password",
        )

    limiter.clear(rate_key)

    refresh_token = new_refresh_token()
    with transaction(conn):
        user_repo.update_password_hash(conn, user_id, hash_password(new_password), iso_utc(now))
        # Thu hồi TẤT CẢ rồi cấp lại một cái — an toàn hơn cố chừa một hàng, vì
        # WHERE id <> :current im lặng không chừa gì nếu :current bị null.
        user_repo.revoke_all_refresh_tokens(conn, user_id, iso_utc(now))
        user_repo.insert_refresh_token(
            conn,
            token_id=new_id(),
            user_id=user_id,
            token_hash=hash_refresh_token(refresh_token),
            expires_at=iso_utc(now + timedelta(seconds=settings.refresh_token_ttl)),
            user_agent=user_agent,
            now=iso_utc(now),
        )
    return refresh_token


def decode_or_raise(token: str, *, secret: str) -> dict:
    try:
        return decode_access_token(token, secret=secret)
    except TokenExpired as error:
        raise AppError("token_expired", 401, message="access token expired") from error
    except TokenInvalid as error:
        raise AppError("token_invalid", 401, message="access token invalid") from error
