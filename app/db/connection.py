"""Vòng đời kết nối SQLite và luật transaction.

`connect()` là hàm DUY NHẤT được gọi sqlite3.connect trong toàn bộ mã nguồn, kể
cả trong test và script chuyển dữ liệu. Lý do: PRAGMA foreign_keys mặc định là
OFF và đặt theo từng kết nối, không theo file. Quên bật ở một chỗ là mọi
REFERENCES trong lược đồ trở thành chú thích trang trí.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


def connect(path: str) -> sqlite3.Connection:
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """BEGIN IMMEDIATE chứ không phải BEGIN.

    BEGIN thường chỉ lấy khoá ghi khi gặp câu ghi đầu tiên, nên một transaction
    bắt đầu bằng câu đọc — "kế hoạch nào đang active?" — rồi mới ghi có thể bị
    huỷ giữa chừng vì đụng độ. IMMEDIATE xếp hàng ngay từ đầu.
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
