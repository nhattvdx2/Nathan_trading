"""Nạp danh mục mã giao dịch, và tuỳ chọn dựng tài khoản demo.

Chạy: python -m app.db.seed [--demo]

`--demo` từ chối chạy trên cơ sở dữ liệu đã có người dùng thật — xem cảnh báo
trong docs/van-hanh.html § chạy.
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone

if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    # Console Windows mặc định dùng cp1252 và không in được tiếng Việt có dấu.
    # Server thật chạy trên Linux với locale UTF-8 nên nhánh này chỉ chạm tới
    # khi chạy script trực tiếp trên máy dev Windows.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

from app.config import load_settings
from app.core.i18n import iso_utc
from app.core.security import hash_password, new_id
from app.db.connection import connect, transaction
from app.db.migrate import migrate

SYMBOLS = [
    # code, kind, contract_size, price_digits, quote_currency
    ("XAU/USD", "metal", 100, 1, "USD"),
    ("XAG/USD", "metal", 5000, 3, "USD"),
    ("EUR/USD", "forex", 100000, 4, "USD"),
    ("GBP/USD", "forex", 100000, 4, "USD"),
    ("NAS100", "index", 1, 0, "USD"),
    ("SPX500", "index", 1, 1, "USD"),
    ("USOIL", "energy", 1000, 2, "USD"),
]

SYMBOL_NAMES = {
    "XAU/USD": {"vi": "Vàng / Đô la Mỹ", "en": "Gold / US Dollar"},
    "XAG/USD": {"vi": "Bạc / Đô la Mỹ", "en": "Silver / US Dollar"},
    "EUR/USD": {"vi": "Euro / Đô la Mỹ", "en": "Euro / US Dollar"},
    "GBP/USD": {"vi": "Bảng Anh / Đô la Mỹ", "en": "British Pound / US Dollar"},
    "NAS100": {"vi": "Chỉ số Nasdaq 100", "en": "Nasdaq 100 Index"},
    "SPX500": {"vi": "Chỉ số S&P 500", "en": "S&P 500 Index"},
    "USOIL": {"vi": "Dầu thô WTI", "en": "WTI Crude Oil"},
}


def seed_symbols(conn) -> None:
    with transaction(conn):
        for code, kind, contract_size, price_digits, quote_currency in SYMBOLS:
            conn.execute(
                "INSERT INTO symbols (code, kind, contract_size, price_digits, quote_currency, is_active) "
                "VALUES (?, ?, ?, ?, ?, 1) "
                "ON CONFLICT (code) DO UPDATE SET kind=excluded.kind, contract_size=excluded.contract_size, "
                "price_digits=excluded.price_digits, quote_currency=excluded.quote_currency",
                (code, kind, contract_size, price_digits, quote_currency),
            )
            for locale, name in SYMBOL_NAMES[code].items():
                conn.execute(
                    "INSERT INTO symbol_names (symbol_code, locale, display_name) VALUES (?, ?, ?) "
                    "ON CONFLICT (symbol_code, locale) DO UPDATE SET display_name = excluded.display_name",
                    (code, locale, name),
                )


def seed_demo_account(conn) -> None:
    existing = conn.execute("SELECT COUNT(*) AS n FROM users WHERE is_demo = 0").fetchone()["n"]
    if existing:
        print("Từ chối: đã có người dùng không phải demo trong cơ sở dữ liệu.", file=sys.stderr)
        raise SystemExit(1)

    now = datetime.now(timezone.utc).replace(microsecond=0)
    with transaction(conn):
        user_id = new_id()
        conn.execute(
            "INSERT INTO users (id, email, password_hash, display_name, is_demo, disabled_at, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, 1, NULL, ?, ?) "
            "ON CONFLICT (email) DO NOTHING",
            (user_id, "demo@meridianjournal.vn", hash_password("demo123"), "Minh Trader",
             iso_utc(now), iso_utc(now)),
        )
        row = conn.execute("SELECT id FROM users WHERE email = ?", ("demo@meridianjournal.vn",)).fetchone()
        user_id = row["id"]

        account_row = conn.execute("SELECT id FROM accounts WHERE user_id = ?", (user_id,)).fetchone()
        if account_row is None:
            account_id = new_id()
            conn.execute(
                "INSERT INTO accounts (id, user_id, name, base_currency, initial_capital, created_at) "
                "VALUES (?, ?, 'Tài khoản chính', 'USD', 50000, ?)",
                (account_id, user_id, iso_utc(now - timedelta(days=90))),
            )
        else:
            account_id = account_row["id"]

        _seed_demo_trades(conn, account_id, now)


def _seed_demo_trades(conn, account_id: str, now: datetime) -> None:
    """Gọi từ bên trong transaction của seed_demo_account — không tự mở
    transaction ở đây, BEGIN IMMEDIATE lồng nhau không được sqlite3 hỗ trợ."""
    existing = conn.execute("SELECT COUNT(*) AS n FROM trades WHERE account_id = ?", (account_id,)).fetchone()["n"]
    if existing:
        return

    plan = [
        ("XAU/USD", "buy", 0.3, 2350.0, 2381.4, 3, 40),
        ("XAU/USD", "sell", 0.2, 2390.0, 2375.0, 15, 39),
        ("EUR/USD", "buy", 1.0, 1.0810, 1.0845, 25, 35),
        ("GBP/USD", "buy", 1.0, 1.2610, 1.2685, 40, 20),
        ("NAS100", "sell", 1.0, 19850.0, 19790.0, 55, 12),
        ("SPX500", "buy", 2.0, 5620.0, 5598.0, 60, 10),
        ("XAU/USD", "buy", 0.5, 2400.0, 2392.0, 70, 5),
        ("EUR/USD", "sell", 1.5, 1.0900, 1.0870, 80, 2),
    ]
    from app.core.money import realized_pnl
    from app.repositories.symbol_repo import get_symbol

    for symbol_code, direction, size, open_price, close_price, days_ago, hold_hours in plan:
        symbol = get_symbol(conn, symbol_code)
        opened_at = now - timedelta(days=days_ago, hours=hold_hours)
        closed_at = opened_at + timedelta(hours=hold_hours)
        pnl = realized_pnl(direction, open_price, close_price, size, symbol["contract_size"])
        conn.execute(
            """
            INSERT INTO trades (id, account_id, plan_id, symbol_code, direction, size, open_price,
                                 opened_at, close_price, closed_at, pnl, stop_loss, take_profit,
                                 fee, contract_size, note)
            VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, 0, ?, NULL)
            """,
            (new_id(), account_id, symbol_code, direction, size, open_price,
             iso_utc(opened_at), close_price, iso_utc(closed_at), pnl, symbol["contract_size"]),
        )
        conn.execute(
            "INSERT INTO quotes (symbol_code, bid, ask, mid, source, updated_at) VALUES (?, ?, ?, ?, 'manual', ?) "
            "ON CONFLICT (symbol_code) DO UPDATE SET mid = excluded.mid, updated_at = excluded.updated_at",
            (symbol_code, close_price - 0.2, close_price + 0.2, close_price, iso_utc(now)),
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true", help="Tạo tài khoản demo và vài lệnh mẫu")
    args = parser.parse_args()

    settings = load_settings()
    conn = connect(settings.db_path)
    try:
        applied = migrate(conn)
        if applied:
            print(f"Đã chạy migration: {', '.join(applied)}")
        seed_symbols(conn)
        print(f"Đã nạp {len(SYMBOLS)} mã giao dịch.")
        if args.demo:
            seed_demo_account(conn)
            print("Đã tạo tài khoản demo: demo@meridianjournal.vn / demo123")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
