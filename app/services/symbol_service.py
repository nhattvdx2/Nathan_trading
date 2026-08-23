"""Danh mục và báo giá — docs/api-symbols.html."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from app.core.errors import AppError
from app.core.i18n import iso_utc, parse_iso
from app.repositories import symbol_repo

STALE_AFTER_SECONDS = 120


def list_symbols(conn: sqlite3.Connection, locale: str, *, active_only: bool) -> list[dict]:
    rows = symbol_repo.list_symbols(conn, locale, active_only=active_only)
    return [
        {
            "code": r["code"],
            "display_name": r["display_name"],
            "kind": r["kind"],
            "price_digits": r["price_digits"],
            "contract_size": r["contract_size"],
            "quote_currency": r["quote_currency"],
            "is_active": bool(r["is_active"]),
        }
        for r in rows
    ]


def _quote_shape(row: sqlite3.Row, now: datetime) -> dict:
    updated = parse_iso(row["updated_at"])
    age = int((now - updated).total_seconds())
    return {
        "symbol_code": row["symbol_code"],
        "price_digits": row["price_digits"],
        "bid": row["bid"],
        "ask": row["ask"],
        "mid": row["mid"],
        "source": row["source"],
        "updated_at": row["updated_at"],
        "age_seconds": age,
        "is_stale": age > STALE_AFTER_SECONDS,
    }


def list_quotes(conn: sqlite3.Connection, now: datetime) -> dict:
    rows = symbol_repo.list_quotes(conn)
    return {"items": [_quote_shape(r, now) for r in rows], "as_of": iso_utc(now)}


def upsert_quote(
    conn: sqlite3.Connection, *, symbol_code: str, mid: float | None, bid: float | None,
    ask: float | None, now: datetime,
) -> dict:
    if symbol_repo.get_symbol(conn, symbol_code) is None:
        raise AppError("symbol_not_found", 404, field="symbolCode", message=f"unknown symbol {symbol_code}")

    if bid is not None and ask is not None and ask < bid:
        raise AppError(
            "validation_failed", 422, field="ask",
            message=f"ask {ask} is below bid {bid}",
        )

    if mid is None:
        if bid is not None and ask is not None:
            mid = round((bid + ask) / 2, 10)
        else:
            raise AppError(
                "validation_failed", 422, field="mid",
                message="mid is required unless both bid and ask are given",
            )

    # updated_at LUÔN từ ctx.now của server — client không được đặt thời điểm
    # báo giá, xem docs/api-symbols.html.
    symbol_repo.upsert_quote(
        conn, symbol_code=symbol_code, bid=bid, ask=ask, mid=mid, source="manual", now=iso_utc(now)
    )
    price_digits = symbol_repo.get_symbol(conn, symbol_code)["price_digits"]
    row = symbol_repo.get_quote(conn, symbol_code)
    return _quote_shape({**dict(row), "price_digits": price_digits}, now)
