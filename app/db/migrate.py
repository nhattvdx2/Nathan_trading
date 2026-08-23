"""Migration đơn giản nhất còn dùng được.

Không dùng Alembic: nó sinh migration bằng cách so sánh model ORM với lược đồ,
mà ở đây không có model ORM — đầu vào của nó không tồn tại.

Luật: file đã chạy trên bất kỳ máy nào thì KHÔNG sửa nữa, viết file mới.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterator

from app.core.i18n import iso_utc
from app.core.security import utcnow
from app.db.connection import transaction

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def split_statements(sql: str) -> Iterator[str]:
    """Tách file .sql thành từng câu lệnh.

    Không dùng `executescript`: nó tự COMMIT transaction đang mở trước khi chạy,
    nên một migration hỏng giữa chừng sẽ để lại nửa lược đồ. Tách tay rồi chạy
    trong một transaction thì hoặc cả file vào, hoặc không gì vào.
    """
    buffer: list[str] = []
    in_string = False
    index = 0
    while index < len(sql):
        char = sql[index]
        if in_string:
            buffer.append(char)
            if char == "'":
                in_string = False
        elif char == "'":
            in_string = True
            buffer.append(char)
        elif char == "-" and sql[index : index + 2] == "--":
            end = sql.find("\n", index)
            index = len(sql) if end == -1 else end
            continue
        elif char == ";":
            statement = "".join(buffer).strip()
            if statement:
                yield statement
            buffer = []
        else:
            buffer.append(char)
        index += 1
    tail = "".join(buffer).strip()
    if tail:
        yield tail


def migrate(conn: sqlite3.Connection) -> list[str]:
    """Chạy các migration chưa áp dụng, trả về danh sách version vừa chạy."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        "  version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    done = {row["version"] for row in conn.execute("SELECT version FROM schema_migrations")}
    applied: list[str] = []
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if path.stem in done:
            continue
        with transaction(conn):
            for statement in split_statements(path.read_text(encoding="utf-8")):
                conn.execute(statement)
            conn.execute(
                "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                (path.stem, iso_utc(utcnow())),
            )
        applied.append(path.stem)
    return applied
