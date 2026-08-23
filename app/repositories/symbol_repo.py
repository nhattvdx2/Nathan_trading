"""symbols · symbol_names · quotes."""

from __future__ import annotations

import sqlite3


def list_symbols(conn: sqlite3.Connection, locale: str, *, active_only: bool) -> list[sqlite3.Row]:
    sql = [
        "SELECT s.code, s.kind, s.price_digits, s.contract_size, s.quote_currency, s.is_active,",
        "       COALESCE(n_loc.display_name, n_vi.display_name, s.code) AS display_name",
        "FROM symbols s",
        "LEFT JOIN symbol_names n_loc ON n_loc.symbol_code = s.code AND n_loc.locale = ?",
        "LEFT JOIN symbol_names n_vi  ON n_vi.symbol_code  = s.code AND n_vi.locale  = 'vi'",
    ]
    args: list = [locale]
    if active_only:
        sql.append("WHERE s.is_active = 1")
    sql.append("ORDER BY s.code")
    return conn.execute(" ".join(sql), args).fetchall()


def get_symbol(conn: sqlite3.Connection, code: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM symbols WHERE code = ?", (code,)).fetchone()


def is_active(conn: sqlite3.Connection, code: str) -> bool | None:
    row = conn.execute("SELECT is_active FROM symbols WHERE code = ?", (code,)).fetchone()
    return None if row is None else bool(row["is_active"])


# --------------------------------------------------------------------- quotes

def get_quote(conn: sqlite3.Connection, symbol_code: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM quotes WHERE symbol_code = ?", (symbol_code,)
    ).fetchone()


def list_quotes(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT q.*, s.price_digits FROM quotes q JOIN symbols s ON s.code = q.symbol_code "
        "ORDER BY q.symbol_code"
    ).fetchall()


def upsert_quote(
    conn: sqlite3.Connection,
    *,
    symbol_code: str,
    bid: float | None,
    ask: float | None,
    mid: float,
    source: str,
    now: str,
) -> None:
    conn.execute(
        "INSERT INTO quotes (symbol_code, bid, ask, mid, source, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?) "
        "ON CONFLICT (symbol_code) DO UPDATE SET bid = excluded.bid, ask = excluded.ask, "
        "mid = excluded.mid, source = excluded.source, updated_at = excluded.updated_at",
        (symbol_code, bid, ask, mid, source, now),
    )


def quotes_by_code(conn: sqlite3.Connection, codes: list[str]) -> dict[str, sqlite3.Row]:
    if not codes:
        return {}
    placeholders = ",".join("?" for _ in codes)
    rows = conn.execute(
        f"SELECT * FROM quotes WHERE symbol_code IN ({placeholders})", codes
    ).fetchall()
    return {row["symbol_code"]: row for row in rows}
