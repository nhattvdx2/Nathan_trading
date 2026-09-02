"""hot_news — tin nóng tapchiphowall.com, dữ liệu DÙNG CHUNG, không theo account."""

from __future__ import annotations

import sqlite3


def upsert_many(conn: sqlite3.Connection, items: list[dict], fetched_at: str) -> int:
    """Chèn tin CHƯA từng thấy (khoá theo `id` gốc từ nguồn) — tin nóng không
    có khái niệm "sửa lại", chỉ có tin mới, nên trùng `id` thì bỏ qua thay vì
    UPDATE. Trả số tin MỚI vừa thêm."""
    inserted = 0
    for item in items:
        cur = conn.execute(
            "INSERT OR IGNORE INTO hot_news (id, text, source, published_at, fetched_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (item["id"], item["text"], item["source"], item["published_at"], fetched_at),
        )
        inserted += cur.rowcount
    return inserted


def list_recent(conn: sqlite3.Connection, limit: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM hot_news ORDER BY published_at DESC LIMIT ?", (limit,)
    ).fetchall()


def delete_expired(conn: sqlite3.Connection, before_utc: str) -> int:
    cur = conn.execute("DELETE FROM hot_news WHERE published_at < ?", (before_utc,))
    return cur.rowcount
