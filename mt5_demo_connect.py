from __future__ import annotations

import argparse
import os
from getpass import getpass

import MetaTrader5 as mt5


def env_int(name: str) -> int | None:
    value = os.getenv(name)
    if not value:
        return None
    try:
        return int(value)
    except ValueError as exc:
        raise SystemExit(f"{name} must be a number") from exc


def raise_mt5_error(message: str) -> None:
    code, detail = mt5.last_error()
    raise RuntimeError(f"{message}: {code} {detail}")


def connect_mt5(
    path: str | None,
    login: int | None,
    password: str | None,
    server: str | None,
) -> None:
    init_kwargs = {}
    if path:
        init_kwargs["path"] = path

    if not mt5.initialize(**init_kwargs):
        raise_mt5_error("Cannot initialize MT5 terminal")

    if login is None and password is None and server is None:
        return

    if login is None or not password or not server:
        raise RuntimeError("login, password, and server are required when using account login")

    if not mt5.login(login=login, password=password, server=server):
        raise_mt5_error("Cannot login to MT5 demo account")


def print_connection_info() -> None:
    terminal = mt5.terminal_info()
    account = mt5.account_info()

    if terminal is None:
        raise_mt5_error("Cannot read MT5 terminal info")
    if account is None:
        raise_mt5_error("Cannot read MT5 account info")

    print("MT5 terminal connected")
    print(f"Terminal company: {terminal.company}")
    print(f"Terminal name: {terminal.name}")
    print(f"Account login: {account.login}")
    print(f"Account server: {account.server}")
    print(f"Account name: {account.name}")
    print(f"Account currency: {account.currency}")
    print(f"Account balance: {account.balance}")
    print(f"Account equity: {account.equity}")


def check_symbols(symbols: list[str]) -> None:
    for symbol in symbols:
        info = mt5.symbol_info(symbol)
        if info is None:
            print(f"Symbol not found: {symbol}")
            continue

        if not info.visible and not mt5.symbol_select(symbol, True):
            print(f"Symbol found but cannot select in Market Watch: {symbol}")
            continue

        tick = mt5.symbol_info_tick(symbol)
        bid = tick.bid if tick else "n/a"
        ask = tick.ask if tick else "n/a"
        print(f"Symbol OK: {symbol} | bid={bid} ask={ask}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Connect to an MT5 demo account.")
    parser.add_argument(
        "--path",
        default=os.getenv("MT5_PATH"),
        help="Optional path to terminal64.exe. Can also use MT5_PATH.",
    )
    parser.add_argument(
        "--login",
        type=int,
        default=env_int("MT5_LOGIN"),
        help="MT5 demo login number. Can also use MT5_LOGIN.",
    )
    parser.add_argument(
        "--password",
        default=os.getenv("MT5_PASSWORD"),
        help="MT5 demo password. Can also use MT5_PASSWORD.",
    )
    parser.add_argument(
        "--server",
        default=os.getenv("MT5_SERVER"),
        help="MT5 broker server name. Can also use MT5_SERVER.",
    )
    parser.add_argument(
        "--ask-password",
        action="store_true",
        help="Prompt for the MT5 password instead of reading MT5_PASSWORD or --password.",
    )
    parser.add_argument(
        "--symbols",
        nargs="*",
        default=[],
        help="Optional symbols to verify after connecting. Example: XAUUSD.s",
    )
    args = parser.parse_args()

    password = getpass("MT5 password: ") if args.ask_password else args.password

    try:
        connect_mt5(
            path=args.path,
            login=args.login,
            password=password,
            server=args.server,
        )
        print_connection_info()
        if args.symbols:
            check_symbols(args.symbols)
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
