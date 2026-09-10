"""Lệnh giao dịch — docs/api-trades.html.

Lệnh đang mở và lệnh đã đóng là CÙNG MỘT BẢN GHI. contract_size được chụp lại
lúc mở, không join sang symbols lúc đọc — nếu nhà môi giới đổi quy cách hợp
đồng, lịch sử cũ vẫn tính đúng.
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime, timedelta

from app.core.errors import AppError
from app.core.i18n import day_bounds, iso_utc, parse_iso, range_bounds
from app.core.money import floating_pnl, money, ratio, realized_pnl
from app.core.security import new_id
from app.repositories import plan_repo, symbol_repo, trade_repo
from app.services import price_feed_service

DEFAULT_HISTORY_DAYS = 90
STALE_AFTER_SECONDS = 120


def _current_action(conn: sqlite3.Connection, account_id: str, now: datetime) -> dict:
    """Tính hành động từ các *vị thế*, không tính riêng từng lệnh.

    Một vị thế gồm lệnh khởi đầu và mọi lệnh nhồi trỏ tới nó. Vị thế chỉ hoàn
    tất khi toàn bộ các lệnh đã đóng; kết quả ròng là tổng pnl + fee và thời
    gian đóng là mốc đóng muộn nhất của nhóm.
    """
    positions: dict[str, list[sqlite3.Row]] = {}
    for leg in trade_repo.list_position_legs(conn, account_id):
        root_id = leg["parent_trade_id"] or leg["id"]
        positions.setdefault(root_id, []).append(leg)

    open_positions = [legs for legs in positions.values() if any(leg["closed_at"] is None for leg in legs)]
    if open_positions:
        has_addon = any(
            leg["parent_trade_id"] is not None
            for legs in open_positions
            for leg in legs
        )
        return {
            "code": "check_plan" if has_addon else "watch_ema50_m5",
            "cooldown_minutes": None,
            "available_at": None,
        }

    completed: list[tuple[datetime, float]] = []
    for legs in positions.values():
        if not legs or any(leg["closed_at"] is None for leg in legs):
            continue
        closed_at = max(parse_iso(leg["closed_at"]) for leg in legs)
        net_pnl = sum(float(leg["pnl"] or 0) + float(leg["fee"] or 0) for leg in legs)
        completed.append((closed_at, net_pnl))

    if not completed:
        return {"code": "entry_allowed", "cooldown_minutes": None, "available_at": None}

    completed.sort(key=lambda item: item[0], reverse=True)
    latest_closed_at, latest_pnl = completed[0]
    if latest_pnl >= 0:
        cooldown_minutes = 15
    elif len(completed) >= 2 and completed[1][1] >= 0:
        cooldown_minutes = 30
    else:
        # Không có vị thế trước nữa cũng dùng mức thận trọng nhất sau một lệnh lỗ.
        cooldown_minutes = 60

    available_at = latest_closed_at + timedelta(minutes=cooldown_minutes)
    return {
        "code": "entry_allowed" if now >= available_at else "observe_market",
        "cooldown_minutes": cooldown_minutes,
        "available_at": iso_utc(available_at),
    }


# --------------------------------------------------------------------- output

def _shape_closed(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "symbol_code": row["symbol_code"],
        "price_digits": row["price_digits"],
        "direction": row["direction"],
        "size": row["size"],
        "open_price": row["open_price"],
        "close_price": row["close_price"],
        "pnl": money(row["pnl"]),
        "fee": money(row["fee"]),
        "stop_loss": row["stop_loss"],
        "take_profit": row["take_profit"],
        "opened_at": row["opened_at"],
        "closed_at": row["closed_at"],
        "plan_id": row["plan_id"],
        "note": row["note"],
        "is_good": bool(row["is_good"]),
        "parent_trade_id": row["parent_trade_id"],
    }


def _shape_open(row: sqlite3.Row) -> dict:
    current_price = row["quote_mid"] if "quote_mid" in row.keys() else None
    fpnl = None
    if current_price is not None:
        fpnl = floating_pnl(row["direction"], row["open_price"], current_price, row["size"], row["contract_size"])
    return {
        "id": row["id"],
        "symbol_code": row["symbol_code"],
        "price_digits": row["price_digits"],
        "direction": row["direction"],
        "size": row["size"],
        "open_price": row["open_price"],
        "current_price": current_price,
        "floating_pnl": fpnl,
        "stop_loss": row["stop_loss"],
        "take_profit": row["take_profit"],
        "opened_at": row["opened_at"],
        "plan_id": row["plan_id"],
        "note": row["note"],
        "is_good": bool(row["is_good"]),
        "parent_trade_id": row["parent_trade_id"],
    }


# --------------------------------------------------------------------- lịch sử

def list_closed(
    conn: sqlite3.Connection,
    account_id: str,
    *,
    result: str | None,
    from_day: date | None,
    to_day: date | None,
    symbol_code: str | None,
    plan_id: str | None,
    sort: str,
    direction: str,
    page: int,
    page_size: int,
    tz,
    today: date,
) -> dict:
    if from_day and to_day and from_day > to_day:
        raise AppError("invalid_date_range", 400, field="from", message=f"from {from_day} > to {to_day}")

    from_utc, to_utc = range_bounds(
        from_day, to_day, tz, default_days=DEFAULT_HISTORY_DAYS, today=today
    )

    items, summary = trade_repo.list_closed(
        conn, account_id, result=result, from_utc=from_utc, to_utc=to_utc,
        symbol_code=symbol_code, plan_id=plan_id, sort=sort, direction=direction,
        page=page, page_size=page_size,
    )
    total = trade_repo.count_closed(
        conn, account_id, result=result, from_utc=from_utc, to_utc=to_utc,
        symbol_code=symbol_code, plan_id=plan_id,
    )

    return {
        "items": [_shape_closed(r) for r in items],
        "summary": {
            "count": summary["count"] or 0,
            "win_rate": ratio(summary["win_count"], summary["count"]),
            "total_pnl": money(summary["total_pnl"]),
        },
        "page": page,
        "page_size": page_size,
        "total": total,
    }


def list_open(
    conn: sqlite3.Connection, account_id: str, now: datetime, price_provider=None, *, force_refresh: bool = False,
) -> dict:
    price_feed_service.ensure_fresh_xauusd_quote(conn, price_provider, now, force=force_refresh)
    rows = trade_repo.list_open(conn, account_id)

    total_floating = 0.0
    oldest_quote_at: datetime | None = None
    any_missing_quote = False

    items = []
    for row in rows:
        shaped = _shape_open(row)
        items.append(shaped)
        if shaped["floating_pnl"] is not None:
            total_floating += shaped["floating_pnl"]
            quote_at = parse_iso(row["quote_updated_at"])
            if oldest_quote_at is None or quote_at < oldest_quote_at:
                oldest_quote_at = quote_at
        else:
            any_missing_quote = True

    is_stale = any_missing_quote
    age_seconds = None
    if oldest_quote_at is not None:
        age_seconds = int((now - oldest_quote_at).total_seconds())
        is_stale = is_stale or age_seconds > STALE_AFTER_SECONDS

    return {
        "items": items,
        "total_floating_pnl": money(total_floating),
        "quotes_as_of": iso_utc(oldest_quote_at) if oldest_quote_at else None,
        "quotes_stale": is_stale,
        "quotes_age_seconds": age_seconds,
        "current_action": _current_action(conn, account_id, now),
    }


def list_initial_trades(conn: sqlite3.Connection, account_id: str) -> dict:
    """Nguồn cho ô chọn "lệnh cha" — mọi lệnh khởi đầu (không phải lệnh nhồi thêm)."""
    rows = trade_repo.list_initial(conn, account_id)
    return {
        "items": [
            {
                "id": r["id"],
                "symbol_code": r["symbol_code"],
                "direction": r["direction"],
                "size": r["size"],
                "open_price": r["open_price"],
                "opened_at": r["opened_at"],
                "closed_at": r["closed_at"],
            }
            for r in rows
        ],
    }


def get_open_or_closed(conn: sqlite3.Connection, account_id: str, trade_id: str) -> dict:
    row = trade_repo.get(conn, account_id, trade_id)
    if row is None:
        raise AppError("trade_not_found", 404, message=f"trade {trade_id} not found")
    if row["closed_at"] is None:
        quote = symbol_repo.get_quote(conn, row["symbol_code"])
        quote_mid = quote["mid"] if quote is not None else None
        return _shape_open({**dict(row), "quote_mid": quote_mid})
    return _shape_closed(row)


# --------------------------------------------------------------------- mở lệnh

def _check_plan(conn: sqlite3.Connection, account_id: str, plan_id: str) -> None:
    if plan_repo.get(conn, account_id, plan_id) is None:
        raise AppError("plan_not_found", 404, field="planId", message=f"plan {plan_id} not found")


def _check_parent_trade(
    conn: sqlite3.Connection, account_id: str, parent_id: str, *, trade_id: str | None = None,
) -> None:
    """Lệnh cha phải tồn tại, chính nó là lệnh khởi đầu (không có cha), và

    không phải chính lệnh đang sửa — giữ cây quan hệ đúng hai tầng: khởi đầu
    → nhồi thêm, không có nhồi thêm của nhồi thêm.
    """
    if trade_id is not None and parent_id == trade_id:
        raise AppError(
            "validation_failed", 422, field="parentTradeId",
            message="a trade cannot be its own parent",
        )
    parent = trade_repo.get(conn, account_id, parent_id)
    if parent is None:
        raise AppError("trade_not_found", 404, field="parentTradeId", message=f"trade {parent_id} not found")
    if parent["parent_trade_id"] is not None:
        raise AppError(
            "parent_must_be_initial", 422, field="parentTradeId",
            message=f"trade {parent_id} is itself an add-on trade",
        )


def open_trade(conn: sqlite3.Connection, account_id: str, body: dict, now: datetime) -> dict:
    """Vắng closePrice/closedAt → mở lệnh sống. Cả hai có mặt → ghi tay một

    lệnh đã đóng ngay lúc tạo (chép lại giao dịch đã thực hiện nơi khác), pnl
    tính giống hệt close_trade — số GỘP, chưa cộng fee. Xem docs/api-trades.html.
    """
    symbol = symbol_repo.get_symbol(conn, body["symbol_code"])
    if symbol is None:
        raise AppError("symbol_not_found", 404, field="symbolCode", message=f"unknown symbol {body['symbol_code']}")
    if not symbol["is_active"]:
        raise AppError("symbol_inactive", 422, field="symbolCode", message=f"symbol {body['symbol_code']} inactive")

    opened_at = parse_iso(body["opened_at"]) if body.get("opened_at") else now
    if opened_at > now:
        raise AppError("validation_failed", 422, field="openedAt", message="openedAt is in the future")

    plan_id = body.get("plan_id")
    if plan_id:
        _check_plan(conn, account_id, plan_id)
    else:
        # Không gửi plan_id → tự gán vào kế hoạch ngày đang active cùng mã,
        # nếu lệnh mở SAU lúc kế hoạch đó được kích hoạt. Không tự gán lệnh
        # backdate từ trước khi active — xem docs/api-plans.html § kích hoạt.
        active_plan = plan_repo.get_active_daily(conn, account_id, body["symbol_code"])
        if active_plan is not None and iso_utc(opened_at) >= active_plan["activated_at"]:
            plan_id = active_plan["id"]

    if body.get("parent_trade_id"):
        _check_parent_trade(conn, account_id, body["parent_trade_id"])

    close_price = body.get("close_price")
    closed_at_raw = body.get("closed_at")
    if (close_price is None) != (closed_at_raw is None):
        missing = "closePrice" if close_price is None else "closedAt"
        raise AppError(
            "validation_failed", 422, field=missing,
            message="closePrice and closedAt must be provided together",
        )

    closed_at = None
    pnl = None
    if close_price is not None:
        closed_at = parse_iso(closed_at_raw)
        if closed_at > now:
            raise AppError("validation_failed", 422, field="closedAt", message="closedAt is in the future")
        if closed_at < opened_at:
            raise AppError("closed_before_opened", 422, field="closedAt", message="closedAt precedes openedAt")
        pnl = realized_pnl(body["direction"], body["open_price"], close_price, body["size"], symbol["contract_size"])

    trade_id = new_id()
    trade_repo.insert(
        conn,
        {
            "id": trade_id,
            "account_id": account_id,
            "plan_id": plan_id,
            "symbol_code": body["symbol_code"],
            "direction": body["direction"],
            "size": body["size"],
            "open_price": body["open_price"],
            "opened_at": iso_utc(opened_at),
            "close_price": close_price,
            "closed_at": iso_utc(closed_at) if closed_at is not None else None,
            "pnl": pnl,
            "stop_loss": body.get("stop_loss"),
            "take_profit": body.get("take_profit"),
            "fee": body.get("fee", 0.0),
            "contract_size": symbol["contract_size"],  # CHỤP LẠI lúc mở
            "note": body.get("note"),
            "is_good": body.get("is_good", True),
            "parent_trade_id": body.get("parent_trade_id"),
        },
    )
    return get_open_or_closed(conn, account_id, trade_id)


# --------------------------------------------------------------------- đóng lệnh

def close_trade(conn: sqlite3.Connection, account_id: str, trade_id: str, body: dict, now: datetime) -> dict:
    row = trade_repo.get(conn, account_id, trade_id)
    if row is None:
        raise AppError("trade_not_found", 404, message=f"trade {trade_id} not found")
    if row["closed_at"] is not None:
        raise AppError("trade_already_closed", 409, message=f"trade {trade_id} already closed")

    closed_at = parse_iso(body["closed_at"]) if body.get("closed_at") else now
    if closed_at > now:
        raise AppError("validation_failed", 422, field="closedAt", message="closedAt is in the future")
    if closed_at < parse_iso(row["opened_at"]):
        raise AppError("validation_failed", 422, field="closedAt", message="closedAt precedes openedAt")

    fee = body["fee"] if body.get("fee") is not None else row["fee"]
    pnl = realized_pnl(row["direction"], row["open_price"], body["close_price"], row["size"], row["contract_size"])

    updated = trade_repo.close(
        conn, account_id, trade_id,
        close_price=body["close_price"], closed_at=iso_utc(closed_at), pnl=pnl, fee=fee,
        note=body.get("note"), is_good=body.get("is_good"),
    )
    if updated == 0:
        raise AppError("trade_already_closed", 409, message=f"trade {trade_id} already closed")
    return get_open_or_closed(conn, account_id, trade_id)


# --------------------------------------------------------------------- sửa/xoá

_DIRECT_FIELDS = {"note", "is_good", "stop_loss", "take_profit", "fee", "plan_id", "parent_trade_id"}
_RECALC_OPEN_FIELDS = {"open_price", "size", "direction", "opened_at"}
_RECALC_CLOSE_FIELDS = {"close_price", "closed_at"}


def patch_trade(conn: sqlite3.Connection, account_id: str, trade_id: str, fields: dict) -> dict:
    row = trade_repo.get(conn, account_id, trade_id)
    if row is None:
        raise AppError("trade_not_found", 404, message=f"trade {trade_id} not found")

    if fields.get("plan_id"):
        _check_plan(conn, account_id, fields["plan_id"])

    if fields.get("parent_trade_id"):
        if trade_repo.has_children(conn, account_id, trade_id):
            raise AppError(
                "validation_failed", 422, field="parentTradeId",
                message=f"trade {trade_id} already has add-on trades of its own",
            )
        _check_parent_trade(conn, account_id, fields["parent_trade_id"], trade_id=trade_id)

    touches_close_only = bool(_RECALC_CLOSE_FIELDS & fields.keys()) and row["closed_at"] is None
    if touches_close_only:
        raise AppError(
            "validation_failed", 422, field="closePrice",
            message=f"trade {trade_id} is not closed yet",
        )

    update: dict = {k: v for k, v in fields.items() if k in _DIRECT_FIELDS}

    recalc_keys = _RECALC_OPEN_FIELDS | _RECALC_CLOSE_FIELDS
    changed_recalc = {k: v for k, v in fields.items() if k in recalc_keys}
    if changed_recalc:
        update.update(changed_recalc)
        if row["closed_at"] is not None:
            merged = {**dict(row), **changed_recalc}
            update["pnl"] = realized_pnl(
                merged["direction"], merged["open_price"], merged["close_price"],
                merged["size"], merged["contract_size"],
            )

    if trade_repo.update(conn, account_id, trade_id, update) == 0:
        raise AppError("trade_not_found", 404, message=f"trade {trade_id} not found")
    return get_open_or_closed(conn, account_id, trade_id)


def delete_trade(conn: sqlite3.Connection, account_id: str, trade_id: str) -> None:
    if trade_repo.delete(conn, account_id, trade_id) == 0:
        raise AppError("trade_not_found", 404, message=f"trade {trade_id} not found")


# --------------------------------------------------------------------- dùng ở /overview

def session_count(conn: sqlite3.Connection, account_id: str, tz, now: datetime) -> tuple[int, str]:
    today = now.astimezone(tz).date()
    since, _ = day_bounds(today, tz)
    count = trade_repo.session_count(conn, account_id, since)
    return count, since


def list_entered_today(conn: sqlite3.Connection, account_id: str, tz, now: datetime) -> dict:
    """Chi tiết đứng sau thẻ "LỆNH ĐÃ VÀO" ở Tổng quan — CÙNG điều kiện với
    `session_count` (mở từ đầu ngày hôm nay, giờ địa phương), nhưng trả về cả
    dòng lệnh (mở lẫn đóng) thay vì chỉ đếm."""
    today = now.astimezone(tz).date()
    since, _ = day_bounds(today, tz)
    rows = trade_repo.list_entered_since(conn, account_id, since)
    items = [_shape_closed(r) if r["closed_at"] is not None else _shape_open(r) for r in rows]
    return {"items": items, "since": since}
