from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

import MetaTrader5 as mt5
import pandas as pd


TIMEFRAMES = {
    "M1": mt5.TIMEFRAME_M1,
    "M5": mt5.TIMEFRAME_M5,
    "M15": mt5.TIMEFRAME_M15,
    "M30": mt5.TIMEFRAME_M30,
    "H1": mt5.TIMEFRAME_H1,
    "H4": mt5.TIMEFRAME_H4,
    "D1": mt5.TIMEFRAME_D1,
    "W1": mt5.TIMEFRAME_W1,
    "MN1": mt5.TIMEFRAME_MN1,
}

DEFAULT_SYMBOL_ALIASES = {
    "XAU": ["XAUUSD", "XAUUSD.", "GOLD", "Gold", "XAUUSDm"],
    "NAS100": ["NAS100", "NAS100.", "USTEC", "US100", "US100.", "NAS", "NDX100"],
    "SP500": ["US500", "US500.", "SPX500", "SP500", "S&P500", "USA500"],
}


def parse_utc_datetime(value: str) -> datetime:
    formats = ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S")
    for fmt in formats:
        try:
            parsed = datetime.strptime(value, fmt)
            return parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    raise argparse.ArgumentTypeError(
        f"Invalid datetime '{value}'. Use YYYY-MM-DD or 'YYYY-MM-DD HH:MM:SS'."
    )


def connect_mt5(login: int | None, password: str | None, server: str | None) -> None:
    if login and password and server:
        ok = mt5.initialize(login=login, password=password, server=server)
    else:
        ok = mt5.initialize()

    if not ok:
        code, message = mt5.last_error()
        raise RuntimeError(f"Cannot initialize MT5: {code} {message}")


def resolve_symbol(name: str) -> str:
    candidates = DEFAULT_SYMBOL_ALIASES.get(name.upper(), [name])
    candidates = [name, *candidates] if name not in candidates else candidates

    for candidate in candidates:
        info = mt5.symbol_info(candidate)
        if info is None:
            continue
        if not info.visible and not mt5.symbol_select(candidate, True):
            continue
        return candidate

    raise RuntimeError(
        f"Cannot find symbol '{name}'. Open Market Watch in MT5 and check the exact broker symbol name."
    )


def fetch_rates(symbol: str, timeframe: int, start: datetime, end: datetime) -> pd.DataFrame:
    rates = mt5.copy_rates_range(symbol, timeframe, start, end)
    if rates is None:
        code, message = mt5.last_error()
        raise RuntimeError(f"MT5 returned no data for {symbol}: {code} {message}")
    if len(rates) == 0:
        raise RuntimeError(f"No candles found for {symbol} in the requested date range.")

    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    return df[
        [
            "time",
            "open",
            "high",
            "low",
            "close",
            "tick_volume",
            "spread",
            "real_volume",
        ]
    ]


def export_history(
    symbols: list[str],
    timeframe_name: str,
    start: datetime,
    end: datetime,
    output_dir: Path,
) -> None:
    timeframe = TIMEFRAMES[timeframe_name.upper()]
    output_dir.mkdir(parents=True, exist_ok=True)

    for requested_symbol in symbols:
        mt5_symbol = resolve_symbol(requested_symbol)
        candles = fetch_rates(mt5_symbol, timeframe, start, end)

        safe_symbol = mt5_symbol.replace("/", "_").replace("\\", "_").replace(" ", "_")
        output_path = output_dir / f"{safe_symbol}_{timeframe_name.upper()}_{start.date()}_{end.date()}.csv"
        candles.to_csv(output_path, index=False)
        print(f"Saved {len(candles):,} candles: {mt5_symbol} -> {output_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Export MT5 candle history to CSV.")
    parser.add_argument(
        "--symbols",
        nargs="+",
        default=["XAU", "NAS100", "SP500"],
        help="Symbols or aliases to export. Examples: XAU NAS100 SP500 XAUUSD US500",
    )
    parser.add_argument(
        "--timeframe",
        default="H1",
        choices=sorted(TIMEFRAMES),
        help="Candle timeframe.",
    )
    parser.add_argument("--start", required=True, type=parse_utc_datetime, help="UTC start date.")
    parser.add_argument("--end", required=True, type=parse_utc_datetime, help="UTC end date.")
    parser.add_argument("--output-dir", default="data", type=Path, help="Folder for CSV files.")
    parser.add_argument("--login", type=int, help="Optional MT5 login number.")
    parser.add_argument("--password", help="Optional MT5 password.")
    parser.add_argument("--server", help="Optional MT5 broker server name.")
    args = parser.parse_args()

    if args.end <= args.start:
        raise SystemExit("--end must be later than --start")

    try:
        connect_mt5(args.login, args.password, args.server)
        export_history(args.symbols, args.timeframe, args.start, args.end, args.output_dir)
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    main()
