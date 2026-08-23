"""Kế hoạch giao dịch — docs/api-plans.html.

Nhóm nhiều luật nghiệp vụ nhất trong hệ thống. Ba điểm mấu chốt:
- Ghi trong POST /plans chạy trong một transaction (kiểm mã, trùng khoảng,
  tổng phân bổ, rồi mới chèn ba bảng).
- Kích hoạt dựa vào chỉ mục một phần ux_plans_one_active để thắng cuộc đua
  giữa hai request đồng thời — service bắt IntegrityError và dịch nó.
- tradeCount luôn là COUNT(*) tính lại, không phải cột lưu sẵn.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from app.core.errors import AppError
from app.core.i18n import iso_utc
from app.core.money import money
from app.core.security import new_id
from app.db.connection import transaction
from app.repositories import plan_repo, symbol_repo

ALLOCATION_TOLERANCE = 0.0001


# --------------------------------------------------------------------- output

def _shape_daily(row: sqlite3.Row) -> dict:
    return {
        "target_profit": money(row["target_profit"]),
        "max_drawdown": money(row["max_drawdown"]),
        "size": row["size"],
        "time_start": row["time_start"],
        "time_end": row["time_end"],
        "max_trades_per_hour": row["max_trades_per_hour"],
        "max_trades": row["max_trades"],
        "max_losses": row["max_losses"],
    }


def _shape_monthly(row: sqlite3.Row, allocation: list[sqlite3.Row]) -> dict:
    return {
        "start_capital": money(row["start_capital"]),
        "end_capital": money(row["end_capital"]),
        "daily_target": money(row["daily_target"]),
        "daily_max_drawdown": money(row["daily_max_drawdown"]),
        "max_size": row["max_size"],
        "allocation": [{"symbol_code": a["symbol_code"], "weight": a["weight"]} for a in allocation],
    }


def _shape_plan(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    out = {
        "id": row["id"],
        "timeframe": row["timeframe"],
        "status": row["status"],
        "name": row["name"],
        "symbol_code": row["symbol_code"],
        "direction": row["direction"],
        "strategy": row["strategy"],
        "effective_from": row["effective_from"],
        "effective_to": row["effective_to"],
        "activated_at": row["activated_at"],
        "created_at": row["created_at"],
        "trade_count": row["trade_count"],
        "daily": None,
        "monthly": None,
    }
    if row["timeframe"] == "daily":
        daily = plan_repo.get_daily(conn, row["id"])
        if daily is not None:
            out["daily"] = _shape_daily(daily)
    else:
        monthly = plan_repo.get_monthly(conn, row["id"])
        if monthly is not None:
            out["monthly"] = _shape_monthly(monthly, plan_repo.get_allocations(conn, row["id"]))
    return out


def get(conn: sqlite3.Connection, account_id: str, plan_id: str) -> dict:
    row = plan_repo.get(conn, account_id, plan_id)
    if row is None:
        raise AppError("plan_not_found", 404, message=f"plan {plan_id} not found")
    return _shape_plan(conn, row)


def list_plans(
    conn: sqlite3.Connection, account_id: str, *, timeframe: str | None, status: str | None
) -> list[dict]:
    rows = plan_repo.list_by(conn, account_id, timeframe=timeframe, status=status)
    return [_shape_plan(conn, r) for r in rows]


# ------------------------------------------------------------------ tạo mới

def _check_symbol(conn: sqlite3.Connection, code: str, field: str) -> None:
    symbol = symbol_repo.get_symbol(conn, code)
    if symbol is None:
        raise AppError("symbol_not_found", 404, field=field, message=f"unknown symbol {code}")
    if not symbol["is_active"]:
        raise AppError("symbol_inactive", 422, field=field, message=f"symbol {code} is inactive")


def _validate_daily_fields(d: dict) -> None:
    """Ràng buộc liên trường của tab ngày. CHECK trong SQL là lưới an toàn
    cuối cùng — không phải chỗ sinh mã lỗi có ngữ cảnh cho client."""
    if d["time_end"] <= d["time_start"]:
        raise AppError(
            "time_end_must_follow_start", 422, field="timeEnd",
            message=f"timeEnd {d['time_end']} <= timeStart {d['time_start']}",
        )
    if d["max_trades"] < d["max_trades_per_hour"]:
        raise AppError(
            "validation_failed", 422, field="maxTrades",
            message=f"maxTrades {d['max_trades']} < maxTradesPerHour {d['max_trades_per_hour']}",
        )
    if d["max_losses"] > d["max_trades"]:
        raise AppError(
            "validation_failed", 422, field="maxLosses",
            message=f"maxLosses {d['max_losses']} > maxTrades {d['max_trades']}",
        )


def _validate_monthly_fields(m: dict) -> None:
    if m["end_capital"] <= m["start_capital"]:
        raise AppError(
            "end_capital_must_exceed_start", 422, field="endCapital",
            message=f"endCapital {m['end_capital']} <= startCapital {m['start_capital']}",
            params={"min": m["start_capital"]},
        )


def _check_overlap(conn: sqlite3.Connection, account_id: str, body: dict, exclude_id: str = "") -> None:
    conflict = plan_repo.find_overlap(
        conn,
        account_id=account_id,
        timeframe=body["timeframe"],
        symbol_code=body["symbol_code"],
        effective_from=body["effective_from"],
        effective_to=body["effective_to"],
        exclude_id=exclude_id,
    )
    if conflict is not None:
        raise AppError(
            "plan_period_overlaps", 409, field="effectiveFrom",
            message=f"overlaps plan {conflict['id']}",
            params={"name": conflict["name"]},
        )


def create(conn: sqlite3.Connection, account_id: str, body: dict, now: datetime) -> dict:
    if body["timeframe"] == "daily":
        _validate_daily_fields(body)
    else:
        _validate_monthly_fields(body)

    _check_symbol(conn, body["symbol_code"], "symbolCode")

    if body["timeframe"] == "monthly":
        for allocation in body["allocation"]:
            _check_symbol(conn, allocation["symbol_code"], "allocation")
        total = sum(a["weight"] for a in body["allocation"])
        if abs(total - 1.0) > ALLOCATION_TOLERANCE:
            raise AppError(
                "allocation_must_total_100", 422, field="allocation",
                message=f"allocation totals {total}",
                params={"actual": round(total, 4)},
            )

    _check_overlap(conn, account_id, body)

    plan_id = new_id()
    with transaction(conn):
        plan_repo.insert_plan(
            conn,
            plan_id=plan_id,
            account_id=account_id,
            timeframe=body["timeframe"],
            name=body["name"],
            symbol_code=body["symbol_code"],
            direction=body["direction"],
            strategy=body["strategy"],
            effective_from=body["effective_from"],
            effective_to=body["effective_to"],
            created_at=iso_utc(now),
        )
        if body["timeframe"] == "daily":
            plan_repo.insert_daily(conn, plan_id, body)
        else:
            plan_repo.insert_monthly(conn, plan_id, body)
            plan_repo.insert_allocations(conn, plan_id, body["allocation"])

    return get(conn, account_id, plan_id)


# ------------------------------------------------------------------ sửa

_STATUS_TRANSITIONS = {
    "pending": {"cancelled"},
    "active": {"done", "cancelled", "pending"},
    "done": set(),
    "cancelled": set(),
}

_DAILY_FIELDS = {
    "target_profit", "max_drawdown", "size", "time_start", "time_end",
    "max_trades_per_hour", "max_trades", "max_losses",
}
_MONTHLY_FIELDS = {
    "start_capital", "end_capital", "daily_target", "daily_max_drawdown", "max_size",
}
_PLAN_FIELDS = {"name", "direction", "strategy", "effective_from", "effective_to"}


def patch(conn: sqlite3.Connection, account_id: str, plan_id: str, fields: dict, now: datetime) -> dict:
    current = plan_repo.get(conn, account_id, plan_id)
    if current is None:
        raise AppError("plan_not_found", 404, message=f"plan {plan_id} not found")

    if "status" in fields:
        target = fields["status"]
        if target not in _STATUS_TRANSITIONS.get(current["status"], set()):
            raise AppError(
                "plan_already_active", 409,
                message=f"cannot move plan {plan_id} from {current['status']} to {target}",
            )
        if target != "active" and current["activated_at"] is not None:
            fields = {**fields, "activated_at": None}

    if current["status"] in ("done", "cancelled") and set(fields) - {"status"}:
        raise AppError(
            "plan_already_active", 409,
            message=f"plan {plan_id} is {current['status']} and cannot be edited",
        )

    plan_level = {k: v for k, v in fields.items() if k in _PLAN_FIELDS or k == "status" or k == "activated_at"}
    daily_level = {k: v for k, v in fields.items() if k in _DAILY_FIELDS}
    monthly_level = {k: v for k, v in fields.items() if k in _MONTHLY_FIELDS}
    allocation = fields.get("allocation")

    if ("effective_from" in plan_level or "effective_to" in plan_level):
        merged = {
            "timeframe": current["timeframe"],
            "symbol_code": current["symbol_code"],
            "effective_from": plan_level.get("effective_from", current["effective_from"]),
            "effective_to": plan_level.get("effective_to", current["effective_to"]),
        }
        _check_overlap(conn, account_id, merged, exclude_id=plan_id)

    if daily_level and current["timeframe"] == "daily":
        existing_daily = plan_repo.get_daily(conn, plan_id)
        _validate_daily_fields({**dict(existing_daily), **daily_level})

    if monthly_level and current["timeframe"] == "monthly":
        existing_monthly = plan_repo.get_monthly(conn, plan_id)
        _validate_monthly_fields({**dict(existing_monthly), **monthly_level})

    if allocation is not None:
        total = sum(a["weight"] for a in allocation)
        if abs(total - 1.0) > ALLOCATION_TOLERANCE:
            raise AppError(
                "allocation_must_total_100", 422, field="allocation",
                message=f"allocation totals {total}",
                params={"actual": round(total, 4)},
            )
        for a in allocation:
            _check_symbol(conn, a["symbol_code"], "allocation")

    with transaction(conn):
        if plan_level:
            plan_repo.update_plan(conn, account_id, plan_id, plan_level)
        if daily_level:
            plan_repo.update_daily(conn, plan_id, daily_level)
        if monthly_level:
            plan_repo.update_monthly(conn, plan_id, monthly_level)
        if allocation is not None:
            plan_repo.delete_allocations(conn, plan_id)
            plan_repo.insert_allocations(conn, plan_id, allocation)

    return get(conn, account_id, plan_id)


# ------------------------------------------------------------------ kích hoạt

def activate(conn: sqlite3.Connection, account_id: str, plan_id: str, now: datetime) -> dict:
    current = plan_repo.get(conn, account_id, plan_id)
    if current is None:
        raise AppError("plan_not_found", 404, message=f"plan {plan_id} not found")
    if current["status"] != "pending":
        raise AppError(
            "plan_already_active", 409,
            message=f"plan {plan_id} is {current['status']}, cannot activate",
        )

    try:
        with transaction(conn):
            demoted = plan_repo.deactivate_active(conn, account_id, current["timeframe"])
            updated = plan_repo.activate(conn, account_id, plan_id, iso_utc(now))
            if updated == 0:
                raise AppError("plan_not_found", 404, message=f"plan {plan_id} not found")
    except sqlite3.IntegrityError as error:
        # Đụng ux_plans_one_active: một request khác đã kích hoạt một kế hoạch
        # khác trong lúc này thắng cuộc đua.
        raise AppError(
            "plan_already_active", 409,
            message=f"race on activating plan {plan_id}: {error}",
        ) from error

    activated_row = plan_repo.get(conn, account_id, plan_id)
    return {
        "activated": {
            "id": activated_row["id"],
            "status": activated_row["status"],
            "activated_at": activated_row["activated_at"],
        },
        "demoted": (
            {"id": demoted["id"], "status": "pending", "activated_at": None}
            if demoted is not None
            else None
        ),
    }


# ------------------------------------------------------------------ xoá

def delete(conn: sqlite3.Connection, account_id: str, plan_id: str) -> None:
    current = plan_repo.get(conn, account_id, plan_id)
    if current is None:
        raise AppError("plan_not_found", 404, message=f"plan {plan_id} not found")
    if current["status"] == "active":
        raise AppError("plan_is_active", 409, message=f"plan {plan_id} is active")
    count = plan_repo.trade_count(conn, plan_id)
    if count > 0:
        raise AppError(
            "plan_has_trades", 409,
            message=f"plan {plan_id} still has {count} trades",
            params={"count": count},
        )
    plan_repo.delete(conn, account_id, plan_id)
