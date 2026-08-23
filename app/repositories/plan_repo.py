"""plans · plan_daily · plan_monthly · plan_allocations.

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


def get_allocations(conn: sqlite3.Connection, plan_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT symbol_code, weight FROM plan_allocations WHERE plan_id = ? ORDER BY weight DESC",
        (plan_id,),
    ).fetchall()


def find_overlap(
    conn: sqlite3.Connection,
    *,
    account_id: str,
    timeframe: str,
    symbol_code: str,
    effective_from: str,
    effective_to: str,
    exclude_id: str = "",
) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT id, name FROM plans
         WHERE account_id = ? AND timeframe = ? AND symbol_code = ?
           AND status IN ('pending', 'active')
           AND id <> ?
           AND effective_from <= ? AND effective_to >= ?
         LIMIT 1
        """,
        (account_id, timeframe, symbol_code, exclude_id, effective_to, effective_from),
    ).fetchone()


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
                                 time_end, max_trades_per_hour, max_trades, max_losses)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (plan_id, d["target_profit"], d["max_drawdown"], d["size"], d["time_start"],
         d["time_end"], d["max_trades_per_hour"], d["max_trades"], d["max_losses"]),
    )


def insert_monthly(conn: sqlite3.Connection, plan_id: str, m: dict) -> None:
    conn.execute(
        """
        INSERT INTO plan_monthly (plan_id, start_capital, end_capital, daily_target,
                                   daily_max_drawdown, max_size)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (plan_id, m["start_capital"], m["end_capital"], m["daily_target"],
         m["daily_max_drawdown"], m["max_size"]),
    )


def insert_allocations(conn: sqlite3.Connection, plan_id: str, allocation: list[dict]) -> None:
    conn.executemany(
        "INSERT INTO plan_allocations (plan_id, symbol_code, weight) VALUES (?, ?, ?)",
        [(plan_id, a["symbol_code"], a["weight"]) for a in allocation],
    )


def delete_allocations(conn: sqlite3.Connection, plan_id: str) -> None:
    conn.execute("DELETE FROM plan_allocations WHERE plan_id = ?", (plan_id,))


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


def deactivate_active(conn: sqlite3.Connection, account_id: str, timeframe: str) -> sqlite3.Row | None:
    """Hạ kế hoạch active hiện tại (nếu có) trước khi nâng kế hoạch mới."""
    current = conn.execute(
        "SELECT id FROM plans WHERE account_id = ? AND timeframe = ? AND status = 'active'",
        (account_id, timeframe),
    ).fetchone()
    if current is None:
        return None
    conn.execute(
        "UPDATE plans SET status = 'pending', activated_at = NULL WHERE id = ?",
        (current["id"],),
    )
    return current


def activate(conn: sqlite3.Connection, account_id: str, plan_id: str, now: str) -> int:
    """Có thể ném sqlite3.IntegrityError nếu đụng ux_plans_one_active — service
    bắt và dịch thành 409 plan_already_active."""
    cur = conn.execute(
        "UPDATE plans SET status = 'active', activated_at = ? WHERE id = ? AND account_id = ?",
        (now, plan_id, account_id),
    )
    return cur.rowcount


def delete(conn: sqlite3.Connection, account_id: str, plan_id: str) -> int:
    cur = conn.execute("DELETE FROM plans WHERE account_id = ? AND id = ?", (account_id, plan_id))
    return cur.rowcount


def trade_count(conn: sqlite3.Connection, plan_id: str) -> int:
    return conn.execute(
        "SELECT COUNT(*) AS n FROM trades WHERE plan_id = ?", (plan_id,)
    ).fetchone()["n"]
