"""Tài khoản và dòng vốn — docs/api-accounts.html.

Vốn hiện có không bao giờ là một cột: ba thành phần cộng lại khi truy vấn —
initial_capital + net_cash_flow + realized_pnl. `floating_pnl` (lệnh đang mở,
chưa chốt) đứng riêng trong breakdown và ở thẻ "Lệnh đang mở", KHÔNG cộng vào
equity: vốn hiện có chỉ đổi khi một lệnh thực sự đóng, không trồi sụt theo giá
thị trường của lệnh còn đang chạy.

`quotesStale` bật lên khi có lệnh mở mà chưa từng có báo giá — inner JOIN ở
account_repo.equity_components làm lệnh đó biến mất khỏi tổng một cách im
lặng, nên phải tính riêng open_count so với open_with_quote để phát hiện.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from app.core.errors import AppError
from app.core.i18n import iso_utc
from app.core.money import money
from app.core.security import new_id
from app.db.connection import transaction
from app.repositories import account_repo, user_repo
from app.services import price_feed_service


def _to_summary(conn: sqlite3.Connection, row: sqlite3.Row, *, active_account_id: str) -> dict:
    parts = account_repo.equity_components(conn, row["id"])
    equity = money(parts["initial_capital"] + parts["net_cash_flow"] + parts["realized_pnl"])
    return {
        "id": row["id"],
        "name": row["name"],
        "base_currency": row["base_currency"],
        "initial_capital": money(row["initial_capital"]),
        "created_at": row["created_at"],
        "equity": equity,
        "is_active": row["id"] == active_account_id,
    }


def list_accounts(conn: sqlite3.Connection, user_id: str, active_account_id: str) -> dict:
    rows = account_repo.list_for_user(conn, user_id)
    return {"items": [_to_summary(conn, row, active_account_id=active_account_id) for row in rows]}


def create_account(
    conn: sqlite3.Connection, user_id: str, *, name: str, base_currency: str,
    initial_capital: float, active_account_id: str, now: datetime,
) -> dict:
    account_id = new_id()
    account_repo.insert(
        conn, account_id=account_id, user_id=user_id, name=name, base_currency=base_currency,
        initial_capital=initial_capital, now=iso_utc(now),
    )
    row = account_repo.get(conn, account_id)
    return _to_summary(conn, row, active_account_id=active_account_id)


def update_account(
    conn: sqlite3.Connection, user_id: str, account_id: str, *, name: str, base_currency: str,
    initial_capital: float, active_account_id: str,
) -> dict:
    if account_repo.get_for_user(conn, user_id, account_id) is None:
        raise AppError("account_not_found", 404, message=f"account {account_id} not found")

    account_repo.update(
        conn, account_id, name=name, base_currency=base_currency, initial_capital=initial_capital,
    )
    row = account_repo.get(conn, account_id)
    return _to_summary(conn, row, active_account_id=active_account_id)


def delete_account(
    conn: sqlite3.Connection, user_id: str, account_id: str, active_account_id: str, now: datetime,
) -> None:
    if account_repo.get_for_user(conn, user_id, account_id) is None:
        raise AppError("account_not_found", 404, message=f"account {account_id} not found")

    if account_repo.count_for_user(conn, user_id) <= 1:
        raise AppError(
            "last_account", 422, message=f"user {user_id} cannot delete their last account"
        )

    with transaction(conn):
        account_repo.delete(conn, account_id)
        if account_id == active_account_id:
            # Tài khoản vừa xoá là tài khoản đang active — trỏ lại tài khoản
            # còn lại cũ nhất, không để token cũ trỏ vào một hàng đã mất.
            remaining = account_repo.list_for_user(conn, user_id)
            user_repo.set_active_account_id(conn, user_id, remaining[0]["id"], iso_utc(now))


def get_account(conn: sqlite3.Connection, account_id: str, now: datetime, price_provider=None) -> dict:
    price_feed_service.ensure_fresh_xauusd_quote(conn, price_provider, now)

    account_row = account_repo.get(conn, account_id)
    if account_row is None:
        raise AppError("internal_error", 500, message=f"account {account_id} missing")

    parts = account_repo.equity_components(conn, account_id)
    equity = money(parts["initial_capital"] + parts["net_cash_flow"] + parts["realized_pnl"])
    quotes_stale = parts["open_with_quote"] < parts["open_count"]

    return {
        "id": account_row["id"],
        "name": account_row["name"],
        "base_currency": account_row["base_currency"],
        "initial_capital": money(account_row["initial_capital"]),
        "created_at": account_row["created_at"],
        "equity": equity,
        "breakdown": {
            "initial_capital": money(parts["initial_capital"]),
            "net_cash_flow": money(parts["net_cash_flow"]),
            "realized_pnl": money(parts["realized_pnl"]),
            "floating_pnl": money(parts["floating_pnl"]),
        },
        "quotes_stale": quotes_stale,
        "as_of": iso_utc(now),
    }


def list_cash_flows(
    conn: sqlite3.Connection, account_id: str, *, direction: str | None = None,
    from_utc: str | None, to_utc: str | None, page: int, page_size: int,
) -> dict:
    items, total, summary = account_repo.list_cash_flows(
        conn, account_id, direction=direction, from_utc=from_utc, to_utc=to_utc,
        page=page, page_size=page_size,
    )
    total_deposit = money(summary["deposits"])
    total_withdraw = money(summary["withdrawals"])
    return {
        "items": [
            {
                "id": r["id"],
                "occurred_at": r["occurred_at"],
                "direction": r["direction"],
                "amount": money(r["amount"]),
                "note": r["note"],
            }
            for r in items
        ],
        "summary": {
            "total_deposit": total_deposit,
            "total_withdraw": total_withdraw,
            "net_flow": money(total_deposit - total_withdraw),
        },
        "page": page,
        "page_size": page_size,
        "total": total,
    }


def create_cash_flow(
    conn: sqlite3.Connection, account_id: str, *, occurred_at: str, direction: str, amount: float,
    note: str | None, now: datetime,
) -> dict:
    from app.core.i18n import parse_iso
    from app.core.security import new_id

    occurred = parse_iso(occurred_at)
    if occurred > now:
        raise AppError(
            "validation_failed", 422, field="occurredAt",
            message=f"occurredAt {occurred_at} is in the future",
        )

    flow_id = new_id()
    account_repo.insert_cash_flow(
        conn, flow_id=flow_id, account_id=account_id, occurred_at=iso_utc(occurred),
        direction=direction, amount=amount, note=note,
    )
    row = account_repo.get_cash_flow(conn, account_id, flow_id)
    return {
        "id": row["id"],
        "occurred_at": row["occurred_at"],
        "direction": row["direction"],
        "amount": money(row["amount"]),
        "note": row["note"],
    }


def update_cash_flow(
    conn: sqlite3.Connection, account_id: str, flow_id: str, *, occurred_at: str, direction: str,
    amount: float, note: str | None, now: datetime,
) -> dict:
    from app.core.i18n import parse_iso

    occurred = parse_iso(occurred_at)
    if occurred > now:
        raise AppError(
            "validation_failed", 422, field="occurredAt",
            message=f"occurredAt {occurred_at} is in the future",
        )

    updated = account_repo.update_cash_flow(
        conn, account_id, flow_id, occurred_at=iso_utc(occurred), direction=direction,
        amount=amount, note=note,
    )
    if updated == 0:
        raise AppError("cash_flow_not_found", 404, message=f"cash flow {flow_id} not found")

    row = account_repo.get_cash_flow(conn, account_id, flow_id)
    return {
        "id": row["id"],
        "occurred_at": row["occurred_at"],
        "direction": row["direction"],
        "amount": money(row["amount"]),
        "note": row["note"],
    }


def delete_cash_flow(conn: sqlite3.Connection, account_id: str, flow_id: str) -> None:
    if account_repo.delete_cash_flow(conn, account_id, flow_id) == 0:
        raise AppError("cash_flow_not_found", 404, message=f"cash flow {flow_id} not found")
