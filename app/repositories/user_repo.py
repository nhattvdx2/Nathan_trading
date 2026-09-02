"""users · refresh_tokens."""

from __future__ import annotations

import sqlite3


def get_by_email(conn: sqlite3.Connection, email: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM users WHERE email = ? COLLATE NOCASE", (email,)
    ).fetchone()


def get_by_id(conn: sqlite3.Connection, user_id: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()


def default_account_id(conn: sqlite3.Connection, user_id: str) -> str | None:
    row = conn.execute(
        "SELECT id FROM accounts WHERE user_id = ? ORDER BY created_at LIMIT 1", (user_id,)
    ).fetchone()
    return row["id"] if row else None


def resolve_active_account_id(conn: sqlite3.Connection, user_id: str) -> str | None:
    """Tài khoản sẽ được nhét vào claim `act` lúc login/refresh.

    Ưu tiên `users.active_account_id` (chọn bằng /auth/select-account); rơi về
    tài khoản cũ nhất nếu chưa từng chọn, hoặc tài khoản đã chọn không còn
    thuộc user này nữa (bị xoá, hoặc — không nên xảy ra — đổi chủ)."""
    row = conn.execute(
        """
        SELECT a.id FROM users u JOIN accounts a
          ON a.id = u.active_account_id AND a.user_id = u.id
         WHERE u.id = ?
        """,
        (user_id,),
    ).fetchone()
    if row:
        return row["id"]
    return default_account_id(conn, user_id)


def set_active_account_id(conn: sqlite3.Connection, user_id: str, account_id: str, now: str) -> None:
    conn.execute(
        "UPDATE users SET active_account_id = ?, updated_at = ? WHERE id = ?",
        (account_id, now, user_id),
    )


def get_account(conn: sqlite3.Connection, account_id: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()


def update_password_hash(conn: sqlite3.Connection, user_id: str, password_hash: str, now: str) -> None:
    conn.execute(
        "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
        (password_hash, now, user_id),
    )


# ---------------------------------------------------------------- refresh_tokens

def insert_refresh_token(
    conn: sqlite3.Connection,
    *,
    token_id: str,
    user_id: str,
    token_hash: str,
    expires_at: str,
    user_agent: str | None,
    now: str,
) -> None:
    conn.execute(
        "INSERT INTO refresh_tokens (id, user_id, token_hash, expires_at, revoked_at, "
        "user_agent, created_at) VALUES (?, ?, ?, ?, NULL, ?, ?)",
        (token_id, user_id, token_hash, expires_at, user_agent, now),
    )


def get_refresh_token(conn: sqlite3.Connection, token_hash: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM refresh_tokens WHERE token_hash = ?", (token_hash,)
    ).fetchone()


def revoke_refresh_token(conn: sqlite3.Connection, token_id: str, now: str) -> None:
    conn.execute(
        "UPDATE refresh_tokens SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
        (now, token_id),
    )


def revoke_all_refresh_tokens(conn: sqlite3.Connection, user_id: str, now: str) -> None:
    """Thu hồi mọi phiên của người dùng — dùng khi phát hiện refresh token bị
    dùng lại, hoặc khi đổi mật khẩu."""
    conn.execute(
        "UPDATE refresh_tokens SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
        (now, user_id),
    )
