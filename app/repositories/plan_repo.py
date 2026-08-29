"""plans · plan_daily · plan_monthly.

Bốn luật của tầng repository: account_id là tham số đầu tiên; chỉ tham số ràng
buộc, không nối chuỗi; trả Row chứ không trả Pydantic model; không bắt
IntegrityError — nó đi thẳng lên service.
"""

from __future__ import annotations

import sqlite3

_SELECT = "SELECT p.*, (SELECT COUNT(*) FROM trades t WHERE t.plan_id = p.id) AS trade_count FROM plans p"


def get(conn: sqlite3.Connection, account_id: str, plan_id: str) -> sqlite3.Row | None:
    return conn.execute(
        f"{_SELECT} WHERE p.account_id = ? AND p.id = ?", (account_id, plan_id)
    ).fetchone()


def list_by(
    conn: sqlite3.Connection, account_id: str, *, timeframe: str | None, status: str | None
) -> list[sqlite3.Row]:
    sql = [_SELECT, "WHERE p.account_id = ?"]
    args: list = [account_id]
    if timeframe:
        sql.append("AND p.timeframe = ?")
        args.append(timeframe)
    if status:
        sql.append("AND p.status = ?")
        args.append(status)
    sql.append("ORDER BY p.created_at DESC")
    return conn.execute(" ".join(sql), args).fetchall()


def get_daily(conn: sqlite3.Connection, plan_id: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM plan_daily WHERE plan_id = ?", (plan_id,)).fetchone()


def get_monthly(conn: sqlite3.Connection, plan_id: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM plan_monthly WHERE plan_id = ?", (plan_id,)).fetchone()


def insert_plan(
    conn: sqlite3.Connection,
    *,
    plan_id: str,
    account_id: str,
    timeframe: str,
    name: str,
    symbol_code: str,
    direction: str,
    strategy: str,
    effective_from: str,
    effective_to: str,
    created_at: str,
) -> None:
    conn.execute(
        """
        INSERT INTO plans (id, account_id, timeframe, name, symbol_code, direction, status,
                            strategy, effective_from, effective_to, activated_at, created_at)
        VALUES (?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, NULL, ?)
        """,
        (plan_id, account_id, timeframe, name, symbol_code, direction, strategy,
         effective_from, effective_to, created_at),
    )


def insert_daily(conn: sqlite3.Connection, plan_id: str, d: dict) -> None:
    conn.execute(
        """
        INSERT INTO plan_daily (plan_id, target_profit, max_drawdown, size, time_start,
                                 time_end, max_trades_per_hour, max_positions, max_losses, max_size)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (plan_id, d["target_profit"], d["max_drawdown"], d["size"], d["time_start"],
         d["time_end"], d["max_trades_per_hour"], d["max_positions"], d["max_losses"], d["max_size"]),
    )


def insert_monthly(conn: sqlite3.Connection, plan_id: str, m: dict) -> None:
    conn.execute(
        """
        INSERT INTO plan_monthly (plan_id, start_capital, end_capital, daily_target,
                                   daily_max_drawdown, max_size, allocation)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (plan_id, m["start_capital"], m["end_capital"], m["daily_target"],
         m["daily_max_drawdown"], m["max_size"], m["allocation"]),
    )


def update_daily(conn: sqlite3.Connection, plan_id: str, fields: dict) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k} = ?" for k in fields)
    conn.execute(f"UPDATE plan_daily SET {cols} WHERE plan_id = ?", [*fields.values(), plan_id])


def update_monthly(conn: sqlite3.Connection, plan_id: str, fields: dict) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k} = ?" for k in fields)
    conn.execute(f"UPDATE plan_monthly SET {cols} WHERE plan_id = ?", [*fields.values(), plan_id])


def update_plan(conn: sqlite3.Connection, account_id: str, plan_id: str, fields: dict) -> int:
    if not fields:
        return 1
    cols = ", ".join(f"{k} = ?" for k in fields)
    cur = conn.execute(
        f"UPDATE plans SET {cols} WHERE account_id = ? AND id = ?",
        [*fields.values(), account_id, plan_id],
    )
    return cur.rowcount


def get_active_daily(conn: sqlite3.Connection, account_id: str, symbol_code: str) -> sqlite3.Row | None:
    """Kế hoạch ngày đang active của đúng mã này — nguồn tự động gán plan_id
    khi ghi lệnh mới, xem trade_service.open_trade()."""
    return conn.execute(
        "SELECT * FROM plans WHERE account_id = ? AND timeframe = 'daily' "
        "AND status = 'active' AND symbol_code = ?",
        (account_id, symbol_code),
    ).fetchone()


def get_active_monthly(conn: sqlite3.Connection, account_id: str) -> sqlite3.Row | None:
    """Kế hoạch tháng đang active (tối đa một, xem ux_plans_one_active) — nút
    cuối (chưa có kết cục) trên thanh lịch sử "giai đoạn"."""
    return conn.execute(
        "SELECT * FROM plans WHERE account_id = ? AND timeframe = 'monthly' AND status = 'active'",
        (account_id,),
    ).fetchone()


def deactivate_active(conn: sqlite3.Connection, account_id: str, timeframe: str) -> sqlite3.Row | None:
    """Hạ kế hoạch active hiện tại (nếu có) trước khi nâng kế hoạch mới."""
    current = conn.execute(
        "SELECT id FROM plans WHERE account_id = ? AND timeframe = ? AND status = 'active'",
        (account_id, timeframe),
    ).fetchone()
    if current is None:
        return None
    conn.execute(
        "UPDATE plans SET status = 'pending', activated_at = NULL, started_capital = NULL WHERE id = ?",
        (current["id"],),
    )
    return current


def activate(
    conn: sqlite3.Connection, account_id: str, plan_id: str, now: str, started_capital: float,
) -> int:
    """Có thể ném sqlite3.IntegrityError nếu đụng ux_plans_one_active — service
    bắt và dịch thành 409 plan_already_active."""
    cur = conn.execute(
        "UPDATE plans SET status = 'active', activated_at = ?, started_at = ?, started_capital = ? "
        "WHERE id = ? AND account_id = ?",
        (now, now, started_capital, plan_id, account_id),
    )
    return cur.rowcount


def delete(conn: sqlite3.Connection, account_id: str, plan_id: str) -> int:
    cur = conn.execute("DELETE FROM plans WHERE account_id = ? AND id = ?", (account_id, plan_id))
    return cur.rowcount


def trade_count(conn: sqlite3.Connection, plan_id: str) -> int:
    return conn.execute(
        "SELECT COUNT(*) AS n FROM trades WHERE plan_id = ?", (plan_id,)
    ).fetchone()["n"]
