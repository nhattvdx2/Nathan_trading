"""settings — bảng key-value.

Danh sách khoá hợp lệ, kiểu và mặc định nằm ở app/services/settings_service.py
(SPEC). Repository chỉ đọc/ghi thô, không biết khoá nào hợp lệ.
"""

from __future__ import annotations

import sqlite3


def get_all(conn: sqlite3.Connection, user_id: str) -> dict[str, str]:
    rows = conn.execute(
        "SELECT key, value_json FROM settings WHERE user_id = ?", (user_id,)
    ).fetchall()
    return {row["key"]: row["value_json"] for row in rows}


def upsert(conn: sqlite3.Connection, user_id: str, key: str, value_json: str, now: str) -> None:
    conn.execute(
        "INSERT INTO settings (user_id, key, value_json, updated_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (user_id, key) DO UPDATE SET value_json = excluded.value_json, "
        "updated_at = excluded.updated_at",
        (user_id, key, value_json, now),
    )
