"""market_outlooks — nhận định thị trường do người dùng tự viết/lưu, một thẻ
mỗi khung thời gian (D/4H/1H/15M/5M). Tối đa MỘT thẻ hiệu lực mỗi khung tại
một thời điểm (invalidated_at IS NULL) — xem market_outlook_service.create.

Bốn luật của tầng repository: account_id là tham số đầu tiên; chỉ tham số ràng
buộc, không nối chuỗi; trả Row chứ không trả Pydantic model; không bắt
IntegrityError — nó đi thẳng lên service.
"""

from __future__ import annotations

import sqlite3


def list_active(conn: sqlite3.Connection, account_id: str) -> list[sqlite3.Row]:
    """Thẻ đang hiệu lực (tối đa MỘT mỗi khung, xem migration 0016) — không lọc theo ngày."""
    return conn.execute(
        "SELECT * FROM market_outlooks WHERE account_id = ? AND invalidated_at IS NULL "
        "ORDER BY created_at DESC",
        (account_id,),
    ).fetchall()


def list_expired(conn: sqlite3.Connection, account_id: str) -> list[sqlite3.Row]:
    """Lịch sử thẻ đã hết hiệu lực, mới nhất trước."""
    return conn.execute(
        "SELECT * FROM market_outlooks WHERE account_id = ? AND invalidated_at IS NOT NULL "
        "ORDER BY created_at DESC",
        (account_id,),
    ).fetchall()


def deactivate_active_for_timeframe(
    conn: sqlite3.Connection, account_id: str, timeframe: str, at: str
) -> None:
    """Chuyển hết hiệu lực thẻ (nếu có) đang hiệu lực của CÙNG khung — gọi
    trước khi tạo/đổi khung/kích hoạt lại một thẻ để giữ luật tối đa MỘT thẻ
    hiệu lực mỗi khung (xem migration 0016)."""
    conn.execute(
        "UPDATE market_outlooks SET invalidated_at = ?, updated_at = ? "
        "WHERE account_id = ? AND timeframe = ? AND invalidated_at IS NULL",
        (at, at, account_id, timeframe),
    )


def get(conn: sqlite3.Connection, account_id: str, outlook_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM market_outlooks WHERE account_id = ? AND id = ?",
        (account_id, outlook_id),
    ).fetchone()


def insert(
    conn: sqlite3.Connection,
    *,
    outlook_id: str,
    account_id: str,
    timeframe: str,
    trend: str,
    support_zone: str,
    resistance_zone: str,
    special_note: str,
    structure: str,
    current_leg: str,
    ema: str,
    key_level: str,
    invalidation: str,
    h1_in_h4: str,
    m15_in_h1: str,
    momentum: str,
    content: str,
    strategy_date: str,
    created_at: str,
) -> None:
    conn.execute(
        """
        INSERT INTO market_outlooks (
          id, account_id, timeframe, trend, support_zone, resistance_zone,
          special_note, structure, current_leg, ema, key_level, invalidation,
          h1_in_h4, m15_in_h1, momentum, content, strategy_date, created_at,
          updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            outlook_id,
            account_id,
            timeframe,
            trend,
            support_zone,
            resistance_zone,
            special_note,
            structure,
            current_leg,
            ema,
            key_level,
            invalidation,
            h1_in_h4,
            m15_in_h1,
            momentum,
            content,
            strategy_date,
            created_at,
            created_at,
        ),
    )


def update(conn: sqlite3.Connection, account_id: str, outlook_id: str, fields: dict) -> int:
    if not fields:
        return 1
    cols = ", ".join(f"{k} = ?" for k in fields)
    cur = conn.execute(
        f"UPDATE market_outlooks SET {cols} WHERE account_id = ? AND id = ?",
        [*fields.values(), account_id, outlook_id],
    )
    return cur.rowcount


def delete(conn: sqlite3.Connection, account_id: str, outlook_id: str) -> int:
    cur = conn.execute(
        "DELETE FROM market_outlooks WHERE account_id = ? AND id = ?",
        (account_id, outlook_id),
    )
    return cur.rowcount
