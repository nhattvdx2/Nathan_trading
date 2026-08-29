"""strategy_notes — chiến lược giao dịch và bài học kinh nghiệm do người dùng
tự viết/lưu, phân biệt bằng cột `kind`.

Bốn luật của tầng repository: account_id là tham số đầu tiên; chỉ tham số ràng
buộc, không nối chuỗi; trả Row chứ không trả Pydantic model; không bắt
IntegrityError — nó đi thẳng lên service.
"""

from __future__ import annotations

import sqlite3


def list_by(conn: sqlite3.Connection, account_id: str, kind: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM strategy_notes WHERE account_id = ? AND kind = ? "
        "ORDER BY created_at DESC, rowid DESC",
        (account_id, kind),
    ).fetchall()


def get(conn: sqlite3.Connection, account_id: str, note_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM strategy_notes WHERE account_id = ? AND id = ?",
        (account_id, note_id),
    ).fetchone()


def insert(
    conn: sqlite3.Connection,
    *,
    note_id: str,
    account_id: str,
    kind: str,
    title: str,
    content: str,
    created_at: str,
) -> None:
    conn.execute(
        """
        INSERT INTO strategy_notes (id, account_id, kind, title, content, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (note_id, account_id, kind, title, content, created_at, created_at),
    )


def update(conn: sqlite3.Connection, account_id: str, note_id: str, fields: dict) -> int:
    if not fields:
        return 1
    cols = ", ".join(f"{k} = ?" for k in fields)
    cur = conn.execute(
        f"UPDATE strategy_notes SET {cols} WHERE account_id = ? AND id = ?",
        [*fields.values(), account_id, note_id],
    )
    return cur.rowcount


def delete(conn: sqlite3.Connection, account_id: str, note_id: str) -> int:
    cur = conn.execute(
        "DELETE FROM strategy_notes WHERE account_id = ? AND id = ?",
        (account_id, note_id),
    )
    return cur.rowcount
