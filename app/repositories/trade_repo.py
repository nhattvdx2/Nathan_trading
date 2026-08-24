"""trades.

Lệnh đang mở và lệnh đã đóng là CÙNG MỘT BẢN GHI, phân biệt bằng closed_at.
_where_closed dựng đúng một mệnh đề WHERE dùng chung cho truy vấn trang và
truy vấn tổng hợp — hai chỗ dựng điều kiện riêng sẽ làm hai con số nói khác
nhau về cùng một tập dữ liệu.
"""

from __future__ import annotations

import sqlite3

SORT_WHITELIST = {"closedAt": "closed_at", "openedAt": "opened_at", "pnl": "pnl"}


def _where_closed(
    account_id: str,
    *,
    result: str | None,
    from_utc: str | None,
    to_utc: str | None,
    symbol_code: str | None,
    plan_id: str | None,
) -> tuple[str, list]:
    parts = ["account_id = ?", "closed_at IS NOT NULL"]
    args: list = [account_id]
    if result == "win":
        parts.append("(pnl - fee) > 0")
    elif result == "loss":
        parts.append("(pnl - fee) < 0")
    if from_utc:
        parts.append("closed_at >= ?")
        args.append(from_utc)
    if to_utc:
        parts.append("closed_at < ?")
        args.append(to_utc)
    if symbol_code:
        parts.append("symbol_code = ?")
        args.append(symbol_code)
    if plan_id:
        parts.append("plan_id = ?")
        args.append(plan_id)
    return " AND ".join(parts), args


def list_closed(
    conn: sqlite3.Connection,
    account_id: str,
    *,
    result: str | None,
    from_utc: str | None,
    to_utc: str | None,
    symbol_code: str | None,
    plan_id: str | None,
    sort: str,
    direction: str,
    page: int,
    page_size: int,
) -> tuple[list[sqlite3.Row], sqlite3.Row]:
    where, args = _where_closed(
        account_id, result=result, from_utc=from_utc, to_utc=to_utc,
        symbol_code=symbol_code, plan_id=plan_id,
    )

    summary = conn.execute(
        f"""
        SELECT COUNT(*) AS count,
               SUM(CASE WHEN (pnl - fee) > 0 THEN 1 ELSE 0 END) AS win_count,
               COALESCE(SUM(pnl - fee), 0) AS total_pnl
          FROM trades WHERE {where}
        """,
        args,
    ).fetchone()

    sort_col = SORT_WHITELIST.get(sort, "closed_at")
    dir_sql = "ASC" if direction == "asc" else "DESC"
    items = conn.execute(
        f"""
        SELECT t.*, s.price_digits FROM trades t JOIN symbols s ON s.code = t.symbol_code
         WHERE {where}
         ORDER BY t.{sort_col} {dir_sql}
         LIMIT ? OFFSET ?
        """,
        [*args, page_size, (page - 1) * page_size],
    ).fetchall()
    return items, summary


def count_closed(
    conn: sqlite3.Connection, account_id: str, *, result, from_utc, to_utc, symbol_code, plan_id
) -> int:
    where, args = _where_closed(
        account_id, result=result, from_utc=from_utc, to_utc=to_utc,
        symbol_code=symbol_code, plan_id=plan_id,
    )
    return conn.execute(f"SELECT COUNT(*) AS n FROM trades WHERE {where}", args).fetchone()["n"]


def list_open(conn: sqlite3.Connection, account_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT t.*, s.price_digits, q.mid AS quote_mid, q.updated_at AS quote_updated_at
          FROM trades t
          JOIN symbols s ON s.code = t.symbol_code
          LEFT JOIN quotes q ON q.symbol_code = t.symbol_code
         WHERE t.account_id = ? AND t.closed_at IS NULL
         ORDER BY t.opened_at DESC
        """,
        (account_id,),
    ).fetchall()


def get(conn: sqlite3.Connection, account_id: str, trade_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT t.*, s.price_digits FROM trades t JOIN symbols s ON s.code = t.symbol_code "
        "WHERE t.account_id = ? AND t.id = ?",
        (account_id, trade_id),
    ).fetchone()


def insert(conn: sqlite3.Connection, row: dict) -> None:
    """row["close_price"]/["closed_at"]/["pnl"] có thể vắng mặt — ghi tay một

    lệnh đã đóng thẳng từ POST /trades cần cả ba, mở lệnh sống thì cả ba NULL.
    """
    conn.execute(
        """
        INSERT INTO trades (id, account_id, plan_id, symbol_code, direction, size, open_price,
                             opened_at, close_price, closed_at, pnl, stop_loss, take_profit,
                             fee, contract_size, note)
        VALUES (:id, :account_id, :plan_id, :symbol_code, :direction, :size, :open_price,
                :opened_at, :close_price, :closed_at, :pnl, :stop_loss, :take_profit, :fee, :contract_size, :note)
        """,
        {"close_price": None, "closed_at": None, "pnl": None, **row},
    )


def close(conn: sqlite3.Connection, account_id: str, trade_id: str, *, close_price: float,
          closed_at: str, pnl: float, fee: float, note: str | None) -> int:
    """Một câu UPDATE ghi cả ba trường cùng lúc — nửa vời là dữ liệu hỏng."""
    cur = conn.execute(
        """
        UPDATE trades SET close_price = ?, closed_at = ?, pnl = ?, fee = ?,
                           note = COALESCE(?, note)
         WHERE account_id = ? AND id = ? AND closed_at IS NULL
        """,
        (close_price, closed_at, pnl, fee, note, account_id, trade_id),
    )
    return cur.rowcount


def update(conn: sqlite3.Connection, account_id: str, trade_id: str, fields: dict) -> int:
    if not fields:
        return 1
    cols = ", ".join(f"{k} = ?" for k in fields)
    cur = conn.execute(
        f"UPDATE trades SET {cols} WHERE account_id = ? AND id = ?",
        [*fields.values(), account_id, trade_id],
    )
    return cur.rowcount


def delete(conn: sqlite3.Connection, account_id: str, trade_id: str) -> int:
    cur = conn.execute("DELETE FROM trades WHERE account_id = ? AND id = ?", (account_id, trade_id))
    return cur.rowcount


def session_count(conn: sqlite3.Connection, account_id: str, since_utc: str) -> int:
    return conn.execute(
        "SELECT COUNT(*) AS n FROM trades WHERE account_id = ? AND opened_at >= ?",
        (account_id, since_utc),
    ).fetchone()["n"]
