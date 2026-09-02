"""accounts · cash_flows."""

from __future__ import annotations

import sqlite3


def get(conn: sqlite3.Connection, account_id: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()


def get_for_user(conn: sqlite3.Connection, user_id: str, account_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM accounts WHERE id = ? AND user_id = ?", (account_id, user_id)
    ).fetchone()


def list_for_user(conn: sqlite3.Connection, user_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM accounts WHERE user_id = ? ORDER BY created_at", (user_id,)
    ).fetchall()


def count_for_user(conn: sqlite3.Connection, user_id: str) -> int:
    return conn.execute(
        "SELECT COUNT(*) AS n FROM accounts WHERE user_id = ?", (user_id,)
    ).fetchone()["n"]


def insert(
    conn: sqlite3.Connection,
    *,
    account_id: str,
    user_id: str,
    name: str,
    base_currency: str,
    initial_capital: float,
    now: str,
) -> None:
    conn.execute(
        "INSERT INTO accounts (id, user_id, name, base_currency, initial_capital, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (account_id, user_id, name, base_currency, initial_capital, now),
    )


def update(
    conn: sqlite3.Connection,
    account_id: str,
    *,
    name: str,
    base_currency: str,
    initial_capital: float,
) -> int:
    cur = conn.execute(
        "UPDATE accounts SET name = ?, base_currency = ?, initial_capital = ? WHERE id = ?",
        (name, base_currency, initial_capital, account_id),
    )
    return cur.rowcount


def delete(conn: sqlite3.Connection, account_id: str) -> int:
    cur = conn.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
    return cur.rowcount


def equity_components(conn: sqlite3.Connection, account_id: str) -> sqlite3.Row:
    """Bốn thành phần trong một truy vấn. Không lưu tổng thành cột — xem
    core/money.py và docs/api-accounts.html."""
    row = conn.execute(
        """
        SELECT
          a.initial_capital AS initial_capital,
          COALESCE((SELECT SUM(CASE WHEN direction = 'deposit' THEN amount ELSE -amount END)
                      FROM cash_flows WHERE account_id = a.id), 0) AS net_cash_flow,
          COALESCE((SELECT SUM(pnl - fee)
                      FROM trades WHERE account_id = a.id AND closed_at IS NOT NULL), 0) AS realized_pnl,
          COALESCE((SELECT SUM(
                      CASE WHEN t.direction = 'buy'
                           THEN (q.mid - t.open_price)
                           ELSE (t.open_price - q.mid) END
                      * t.size * t.contract_size)
                      FROM trades t JOIN quotes q ON q.symbol_code = t.symbol_code
                     WHERE t.account_id = a.id AND t.closed_at IS NULL), 0) AS floating_pnl,
          (SELECT COUNT(*) FROM trades t WHERE t.account_id = a.id AND t.closed_at IS NULL) AS open_count,
          (SELECT COUNT(*) FROM trades t JOIN quotes q ON q.symbol_code = t.symbol_code
             WHERE t.account_id = a.id AND t.closed_at IS NULL) AS open_with_quote
        FROM accounts a WHERE a.id = ?
        """,
        (account_id,),
    ).fetchone()
    return row


# ------------------------------------------------------------------ cash_flows

def insert_cash_flow(
    conn: sqlite3.Connection,
    *,
    flow_id: str,
    account_id: str,
    occurred_at: str,
    direction: str,
    amount: float,
    note: str | None,
) -> None:
    conn.execute(
        "INSERT INTO cash_flows (id, account_id, occurred_at, direction, amount, note) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (flow_id, account_id, occurred_at, direction, amount, note),
    )


def update_cash_flow(
    conn: sqlite3.Connection,
    account_id: str,
    flow_id: str,
    *,
    occurred_at: str,
    direction: str,
    amount: float,
    note: str | None,
) -> int:
    cur = conn.execute(
        "UPDATE cash_flows SET occurred_at = ?, direction = ?, amount = ?, note = ? "
        "WHERE account_id = ? AND id = ?",
        (occurred_at, direction, amount, note, account_id, flow_id),
    )
    return cur.rowcount


def get_cash_flow(conn: sqlite3.Connection, account_id: str, flow_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM cash_flows WHERE account_id = ? AND id = ?", (account_id, flow_id)
    ).fetchone()


def delete_cash_flow(conn: sqlite3.Connection, account_id: str, flow_id: str) -> int:
    cur = conn.execute(
        "DELETE FROM cash_flows WHERE account_id = ? AND id = ?", (account_id, flow_id)
    )
    return cur.rowcount


def list_cash_flows(
    conn: sqlite3.Connection,
    account_id: str,
    *,
    direction: str | None = None,
    from_utc: str | None,
    to_utc: str | None,
    page: int,
    page_size: int,
) -> tuple[list[sqlite3.Row], int, sqlite3.Row]:
    where = ["account_id = ?"]
    args: list = [account_id]
    if direction:
        where.append("direction = ?")
        args.append(direction)
    if from_utc:
        where.append("occurred_at >= ?")
        args.append(from_utc)
    if to_utc:
        where.append("occurred_at < ?")
        args.append(to_utc)
    clause = " AND ".join(where)

    total = conn.execute(
        f"SELECT COUNT(*) AS n FROM cash_flows WHERE {clause}", args
    ).fetchone()["n"]

    summary = conn.execute(
        f"""
        SELECT
          COALESCE(SUM(CASE WHEN direction = 'deposit' THEN amount ELSE 0 END), 0) AS deposits,
          COALESCE(SUM(CASE WHEN direction = 'withdraw' THEN amount ELSE 0 END), 0) AS withdrawals
        FROM cash_flows WHERE {clause}
        """,
        args,
    ).fetchone()

    items = conn.execute(
        f"SELECT * FROM cash_flows WHERE {clause} ORDER BY occurred_at DESC LIMIT ? OFFSET ?",
        [*args, page_size, (page - 1) * page_size],
    ).fetchall()
    return items, total, summary
