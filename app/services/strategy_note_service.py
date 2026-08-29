"""Chiến lược giao dịch + bài học kinh nghiệm — ghi chú người dùng tự viết,
phân biệt bằng `kind` ('strategy' | 'lesson'). Xem app/repositories/strategy_note_repo.py.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from app.core.errors import AppError
from app.core.i18n import iso_utc
from app.core.security import new_id
from app.db.connection import transaction
from app.repositories import strategy_note_repo


def _shape(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "kind": row["kind"],
        "title": row["title"],
        "content": row["content"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_notes(conn: sqlite3.Connection, account_id: str, kind: str) -> list[dict]:
    return [_shape(r) for r in strategy_note_repo.list_by(conn, account_id, kind)]


def create(conn: sqlite3.Connection, account_id: str, body: dict, now: datetime) -> dict:
    note_id = new_id()
    with transaction(conn):
        strategy_note_repo.insert(
            conn,
            note_id=note_id,
            account_id=account_id,
            kind=body["kind"],
            title=body["title"],
            content=body["content"],
            created_at=iso_utc(now),
        )

    return _shape(strategy_note_repo.get(conn, account_id, note_id))


def update(conn: sqlite3.Connection, account_id: str, note_id: str, fields: dict, now: datetime) -> dict:
    current = strategy_note_repo.get(conn, account_id, note_id)
    if current is None:
        raise AppError("strategy_note_not_found", 404, message=f"strategy note {note_id} not found")

    with transaction(conn):
        strategy_note_repo.update(conn, account_id, note_id, {**fields, "updated_at": iso_utc(now)})

    return _shape(strategy_note_repo.get(conn, account_id, note_id))


def delete(conn: sqlite3.Connection, account_id: str, note_id: str) -> None:
    current = strategy_note_repo.get(conn, account_id, note_id)
    if current is None:
        raise AppError("strategy_note_not_found", 404, message=f"strategy note {note_id} not found")

    with transaction(conn):
        strategy_note_repo.delete(conn, account_id, note_id)
