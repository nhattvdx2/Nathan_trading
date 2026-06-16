from __future__ import annotations

import argparse
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import yfinance as yf


TIMEFRAMES = {
    "M1": "1m",
    "M2": "2m",
    "M5": "5m",
    "M15": "15m",
    "M30": "30m",
    "H1": "1h",
    "D1": "1d",
    "W1": "1wk",
    "MN1": "1mo",
}

SPOT_SYMBOLS = {
    "XAU": ["GC=F"],
    "XAUUSD": ["GC=F"],
    "GOLD": ["GC=F"],
    "NAS": ["^NDX", "NQ=F"],
    "NAS100": ["^NDX", "NQ=F"],
    "NASDAQ100": ["^NDX", "NQ=F"],
    "NDX": ["^NDX", "NQ=F"],
    "SP": ["^GSPC", "ES=F"],
    "SP500": ["^GSPC", "ES=F"],
    "S&P500": ["^GSPC", "ES=F"],
    "US500": ["^GSPC", "ES=F"],
}

INTRADAY_LIMIT_DAYS = {
    "M1": 7,
    "M2": 60,
    "M5": 60,
    "M15": 60,
    "M30": 60,
    "H1": 730,
}

FUTURES_SYMBOLS = {
    "XAU": ["GC=F", "XAUUSD=X"],
    "XAUUSD": ["GC=F", "XAUUSD=X"],
    "GOLD": ["GC=F", "XAUUSD=X"],
    "NAS": ["NQ=F", "^NDX"],
    "NAS100": ["NQ=F", "^NDX"],
    "NASDAQ100": ["NQ=F", "^NDX"],
    "NDX": ["NQ=F", "^NDX"],
    "SP": ["ES=F", "^GSPC"],
    "SP500": ["ES=F", "^GSPC"],
    "S&P500": ["ES=F", "^GSPC"],
    "US500": ["ES=F", "^GSPC"],
}


def parse_date(value: str) -> datetime:
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            pass
    raise argparse.ArgumentTypeError(
        f"Invalid date '{value}'. Use YYYY-MM-DD or 'YYYY-MM-DD HH:MM:SS'."
    )


def resolve_symbols(symbol: str, use_futures: bool) -> list[str]:
    aliases = FUTURES_SYMBOLS if use_futures else SPOT_SYMBOLS
    return aliases.get(symbol.upper(), [symbol])


def validate_timeframe_range(timeframe_name: str, start: datetime) -> None:
    limit_days = INTRADAY_LIMIT_DAYS.get(timeframe_name)
    if limit_days is None:
        return

    cutoff = datetime.now() - timedelta(days=limit_days)
    if start < cutoff:
        raise SystemExit(
            f"Yahoo Finance only provides {timeframe_name} data for about the last "
            f"{limit_days} days. Your start date is {start.date()}, but it must be "
            f"on or after {cutoff.date()} for this timeframe.\n\n"
            f"For older history, use --timeframe D1, for example:\n"
            f"python3 market_history_export.py --symbols XAU NAS100 SP500 "
            f"--timeframe D1 --start {start.date()} --end YYYY-MM-DD"
        )


def normalize_history(df: pd.DataFrame, requested_symbol: str, yahoo_symbol: str) -> pd.DataFrame:
    if df.empty:
        raise RuntimeError(f"No candles returned for {requested_symbol} ({yahoo_symbol}).")

    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)

    df = df.reset_index()
    time_column = "Datetime" if "Datetime" in df.columns else "Date"
    rename_map = {
        time_column: "time",
        "Open": "open",
        "High": "high",
        "Low": "low",
        "Close": "close",
        "Adj Close": "adj_close",
        "Volume": "volume",
    }

    df = df.rename(columns=rename_map)
    df["requested_symbol"] = requested_symbol
    df["source_symbol"] = yahoo_symbol

    ordered_columns = [
        "time",
        "requested_symbol",
        "source_symbol",
        "open",
        "high",
        "low",
        "close",
        "adj_close",
        "volume",
    ]
    existing_columns = [column for column in ordered_columns if column in df.columns]
    return df[existing_columns]


def fetch_history(
    requested_symbol: str,
    timeframe_name: str,
    start: datetime,
    end: datetime,
    use_futures: bool,
) -> pd.DataFrame:
    errors = []
    for yahoo_symbol in resolve_symbols(requested_symbol, use_futures):
        df = yf.download(
            tickers=yahoo_symbol,
            start=start,
            end=end,
            interval=TIMEFRAMES[timeframe_name],
            auto_adjust=False,
            progress=False,
            threads=False,
        )
        if not df.empty:
            return normalize_history(df, requested_symbol, yahoo_symbol)
        errors.append(yahoo_symbol)

    raise RuntimeError(
        f"No candles returned for {requested_symbol}. Tried Yahoo symbols: {', '.join(errors)}"
    )


def export_history(
    symbols: list[str],
    timeframe_name: str,
    start: datetime,
    end: datetime,
    output_dir: Path,
    use_futures: bool,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    for symbol in symbols:
        candles = fetch_history(symbol, timeframe_name, start, end, use_futures)
        source_symbol = candles["source_symbol"].iloc[0]
        safe_symbol = source_symbol.replace("^", "").replace("=", "_").replace("/", "_")
        output_path = output_dir / f"{safe_symbol}_{timeframe_name}_{start.date()}_{end.date()}.csv"
        candles.to_csv(output_path, index=False)
        print(f"Saved {len(candles):,} candles: {symbol} -> {source_symbol} -> {output_path}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export XAU, Nasdaq 100, and S&P 500 candle history to CSV without MT5."
    )
    parser.add_argument(
        "--symbols",
        nargs="+",
        default=["XAU", "NAS100", "SP500"],
        help="Symbols or aliases. Examples: XAU NAS100 SP500 XAUUSD ^NDX ^GSPC GC=F NQ=F ES=F",
    )
    parser.add_argument(
        "--timeframe",
        default="H1",
        choices=sorted(TIMEFRAMES),
        help="Candle timeframe. Intraday data from Yahoo Finance has limited history.",
    )
    parser.add_argument("--start", required=True, type=parse_date, help="Start date.")
    parser.add_argument("--end", required=True, type=parse_date, help="End date.")
    parser.add_argument("--output-dir", default="data", type=Path, help="Folder for CSV files.")
    parser.add_argument(
        "--futures",
        action="store_true",
        help="Use futures tickers: GC=F, NQ=F, ES=F instead of spot/index tickers.",
    )
    args = parser.parse_args()

    if args.end <= args.start:
        raise SystemExit("--end must be later than --start")

    validate_timeframe_range(args.timeframe, args.start)

    export_history(
        symbols=args.symbols,
        timeframe_name=args.timeframe,
        start=args.start,
        end=args.end,
        output_dir=args.output_dir,
        use_futures=args.futures,
    )


if __name__ == "__main__":
    main()
