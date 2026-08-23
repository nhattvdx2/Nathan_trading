"""Băm mật khẩu, ký JWT, sinh refresh token."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError

_hasher = PasswordHasher()

# Băm giả dùng khi không tìm thấy người dùng. Không có nó, request với email
# không tồn tại trả về sau 2ms còn email có thật mất 80ms — chênh lệch đó đủ để
# đếm được từ xa.
_DUMMY_HASH = _hasher.hash("meridian-dummy-password-for-constant-time-login")

ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError):
        return False


def waste_time_like_a_verify() -> None:
    """Chạy một phép băm giả rồi bỏ kết quả — xem chú thích của _DUMMY_HASH."""
    try:
        _hasher.verify(_DUMMY_HASH, "wrong-password")
    except (VerifyMismatchError, VerificationError):
        pass


def new_id() -> str:
    return uuid.uuid4().hex


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def create_access_token(
    *, secret: str, user_id: str, account_id: str, ttl_seconds: int, now: datetime
) -> tuple[str, int]:
    """Trả về (token, expiresIn). `act` là accountId, nhét sẵn để mỗi request
    không phải thêm một câu truy vấn tra tài khoản của người dùng."""
    payload: dict[str, Any] = {
        "sub": user_id,
        "act": account_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl_seconds)).timestamp()),
        "jti": new_id(),
    }
    return jwt.encode(payload, secret, algorithm=ALGORITHM), ttl_seconds


class TokenExpired(Exception):
    pass


class TokenInvalid(Exception):
    pass


def decode_access_token(token: str, *, secret: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, secret, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError as error:
        raise TokenExpired() from error
    except jwt.PyJWTError as error:
        raise TokenInvalid() from error


def new_refresh_token() -> str:
    """32 byte ngẫu nhiên. Không tự chứa gì — mọi thứ tra ở bảng refresh_tokens."""
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    """sha256 chứ không argon2: token đã là 32 byte ngẫu nhiên, không có gì để
    dò, và mỗi request làm mới không nên tốn 80ms."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
