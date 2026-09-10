"""Nhận định thị trường — tối đa 5 thẻ, một thẻ MỖI KHUNG THỜI GIAN
(D/4H/1H/15M/5M) đang hiệu lực, người dùng tự viết/lưu.

"Hiệu lực" không còn theo ngày: một khung chỉ có TỐI ĐA MỘT thẻ hiệu lực tại
một thời điểm (`invalidated_at IS NULL`) — thẻ MỚI TẠO của một khung tự động
khiến thẻ đang hiệu lực trước đó của CÙNG khung chuyển hết hiệu lực, bất kể
thẻ đó tạo ngày nào (xem `create`). Sửa khung của một thẻ đang hiệu lực sang
khung khác cũng áp dụng luật này (xem `update`). Đánh dấu hết hiệu lực thủ
công qua `invalidate`; đưa một thẻ đã hết hiệu lực trở lại hiệu lực qua
`reactivate` — áp dụng lại luật trên, nên thẻ đang hiệu lực hiện tại của
CÙNG khung (nếu có) sẽ tự động hết hiệu lực.

`strategy_date` chỉ còn mang tính thông tin (ngày tạo theo múi giờ người dùng
lúc tạo) — không dùng để lọc/nhóm nữa.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo

from app.core.errors import AppError
from app.core.i18n import iso_utc, local_day
from app.core.security import new_id
from app.db.connection import transaction
from app.repositories import market_outlook_repo

TIMEFRAME_ORDER = ("D", "4H", "1H", "15M", "5M")
CONTEXT_FIELDS = (
    "structure",
    "current_leg",
    "ema",
    "key_level",
    "invalidation",
    "h1_in_h4",
    "m15_in_h1",
    "momentum",
)
CONTEXT_FIELDS_BY_TIMEFRAME = {
    "4H": {"structure", "current_leg", "ema", "key_level", "invalidation"},
    "1H": {"structure", "current_leg", "ema", "h1_in_h4", "momentum"},
    "15M": {"structure", "current_leg", "ema", "m15_in_h1", "momentum"},
}


def _shape(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "content": row["content"],
        "timeframe": row["timeframe"],
        "trend": row["trend"],
        "support_zone": row["support_zone"],
        "resistance_zone": row["resistance_zone"],
        "special_note": row["special_note"],
        "structure": row["structure"],
        "current_leg": row["current_leg"],
        "ema": row["ema"],
        "key_level": row["key_level"],
        "invalidation": row["invalidation"],
        "h1_in_h4": row["h1_in_h4"],
        "m15_in_h1": row["m15_in_h1"],
        "momentum": row["momentum"],
        "strategy_date": row["strategy_date"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "invalidated_at": row["invalidated_at"],
    }


def today(now: datetime, tz: ZoneInfo) -> str:
    return local_day(now, tz).isoformat()


def _context_for_create(timeframe: str, body: dict) -> dict[str, str]:
    allowed = CONTEXT_FIELDS_BY_TIMEFRAME.get(timeframe, set())
    return {field: body.get(field, "") if field in allowed else "" for field in CONTEXT_FIELDS}


def _context_for_update(current: sqlite3.Row, fields: dict) -> dict:
    """Không để dữ liệu riêng của khung cũ đi theo khi người dùng đổi khung."""
    target_timeframe = fields.get("timeframe", current["timeframe"])
    allowed = CONTEXT_FIELDS_BY_TIMEFRAME.get(target_timeframe, set())
    normalized = dict(fields)
    for field in CONTEXT_FIELDS:
        if field not in allowed:
            normalized[field] = ""
        elif field in normalized and normalized[field] is None:
            normalized[field] = ""
    return normalized


def active(conn: sqlite3.Connection, account_id: str) -> list[dict]:
    """Tối đa 5 thẻ đang hiệu lực, một mỗi khung, sắp D > 4H > 1H > 15M > 5M."""
    rows = market_outlook_repo.list_active(conn, account_id)
    by_timeframe = {row["timeframe"]: row for row in rows}
    return [_shape(by_timeframe[tf]) for tf in TIMEFRAME_ORDER if tf in by_timeframe]


def expired(conn: sqlite3.Connection, account_id: str) -> list[dict]:
    """Lịch sử thẻ đã hết hiệu lực, mới nhất trước — không giới hạn số lượng."""
    return [_shape(row) for row in market_outlook_repo.list_expired(conn, account_id)]


def create(conn: sqlite3.Connection, account_id: str, body: dict, now: datetime, tz: ZoneInfo) -> dict:
    outlook_id = new_id()
    created_at = iso_utc(now)
    context = _context_for_create(body["timeframe"], body)
    with transaction(conn):
        # Thẻ mới của khung này là thẻ hiệu lực duy nhất — chuyển hết hiệu lực
        # thẻ đang hiệu lực trước đó của CÙNG khung (nếu có), bất kể ngày tạo.
        market_outlook_repo.deactivate_active_for_timeframe(
            conn, account_id, body["timeframe"], created_at
        )
        market_outlook_repo.insert(
            conn,
            outlook_id=outlook_id,
            account_id=account_id,
            timeframe=body["timeframe"],
            trend=body["trend"],
            support_zone=body.get("support_zone", ""),
            resistance_zone=body.get("resistance_zone", ""),
            special_note=body.get("special_note", ""),
            **context,
            content=body["content"],
            strategy_date=today(now, tz),
            created_at=created_at,
        )

    return _shape(market_outlook_repo.get(conn, account_id, outlook_id))


def update(
    conn: sqlite3.Connection, account_id: str, outlook_id: str, fields: dict, now: datetime
) -> dict:
    current = market_outlook_repo.get(conn, account_id, outlook_id)
    if current is None:
        raise AppError(
            "market_outlook_not_found", 404, message=f"market outlook {outlook_id} not found"
        )

    fields = _context_for_update(current, fields)
    updated_at = iso_utc(now)
    with transaction(conn):
        new_timeframe = fields.get("timeframe")
        is_still_active = current["invalidated_at"] is None
        # Đổi khung một thẻ đang hiệu lực sang khung khác: giữ luật tối đa một
        # thẻ hiệu lực mỗi khung — chuyển hết hiệu lực thẻ đang hiệu lực của
        # khung ĐÍCH (nếu có, và khác chính thẻ đang sửa).
        if is_still_active and new_timeframe and new_timeframe != current["timeframe"]:
            market_outlook_repo.deactivate_active_for_timeframe(
                conn, account_id, new_timeframe, updated_at
            )

        market_outlook_repo.update(
            conn, account_id, outlook_id, {**fields, "updated_at": updated_at}
        )

    return _shape(market_outlook_repo.get(conn, account_id, outlook_id))


def invalidate(conn: sqlite3.Connection, account_id: str, outlook_id: str, now: datetime) -> dict:
    """Đánh dấu một thẻ hết hiệu lực NGAY theo yêu cầu người dùng. Xem
    `reactivate` để đưa lại hiệu lực."""
    current = market_outlook_repo.get(conn, account_id, outlook_id)
    if current is None:
        raise AppError(
            "market_outlook_not_found", 404, message=f"market outlook {outlook_id} not found"
        )

    at = iso_utc(now)
    with transaction(conn):
        market_outlook_repo.update(
            conn, account_id, outlook_id, {"invalidated_at": at, "updated_at": at}
        )

    return _shape(market_outlook_repo.get(conn, account_id, outlook_id))


def reactivate(conn: sqlite3.Connection, account_id: str, outlook_id: str, now: datetime) -> dict:
    """Đưa một thẻ đã hết hiệu lực trở lại hiệu lực NGAY theo yêu cầu người
    dùng. Áp dụng lại luật tối đa một thẻ hiệu lực mỗi khung — chuyển hết
    hiệu lực thẻ đang hiệu lực hiện tại của CÙNG khung (nếu có) trước."""
    current = market_outlook_repo.get(conn, account_id, outlook_id)
    if current is None:
        raise AppError(
            "market_outlook_not_found", 404, message=f"market outlook {outlook_id} not found"
        )
    if current["invalidated_at"] is None:
        raise AppError(
            "market_outlook_already_active", 409,
            message=f"market outlook {outlook_id} is already active",
        )

    at = iso_utc(now)
    with transaction(conn):
        market_outlook_repo.deactivate_active_for_timeframe(
            conn, account_id, current["timeframe"], at
        )
        market_outlook_repo.update(
            conn, account_id, outlook_id, {"invalidated_at": None, "updated_at": at}
        )

    return _shape(market_outlook_repo.get(conn, account_id, outlook_id))


def delete(conn: sqlite3.Connection, account_id: str, outlook_id: str) -> None:
    current = market_outlook_repo.get(conn, account_id, outlook_id)
    if current is None:
        raise AppError(
            "market_outlook_not_found", 404, message=f"market outlook {outlook_id} not found"
        )

    with transaction(conn):
        market_outlook_repo.delete(conn, account_id, outlook_id)
