from __future__ import annotations

import argparse
import csv
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests


OANDA_URLS = {
    "practice": "https://api-fxpractice.oanda.com",
    "live": "https://api-fxtrade.oanda.com",
}

TIMEFRAMES = {
    "M1": "M1",
    "M2": "M2",
    "M4": "M4",
    "M5": "M5",
    "M10": "M10",
    "M15": "M15",
    "M30": "M30",
    "H1": "H1",
    "H2": "H2",
    "H3": "H3",
    "H4": "H4",
    "H6": "H6",
    "H8": "H8",
    "H12": "H12",
    "D1": "D",
    "W1": "W",
    "MN1": "M",
}

TIMEFRAME_DELTAS = {
    "M1": timedelta(minutes=1),
    "M2": timedelta(minutes=2),
    "M4": timedelta(minutes=4),
    "M5": timedelta(minutes=5),
    "M10": timedelta(minutes=10),
    "M15": timedelta(minutes=15),
    "M30": timedelta(minutes=30),
    "H1": timedelta(hours=1),
    "H2": timedelta(hours=2),
    "H3": timedelta(hours=3),
    "H4": timedelta(hours=4),
    "H6": timedelta(hours=6),
    "H8": timedelta(hours=8),
    "H12": timedelta(hours=12),
    "D1": timedelta(days=1),
    "W1": timedelta(weeks=1),
    "MN1": timedelta(days=31),
}

INSTRUMENT_ALIASES = {
    "XAU": "XAU_USD",
    "XAUUSD": "XAU_USD",
    "XAUUSD.S": "XAU_USD",
    "XAU_USD": "XAU_USD",
    "GOLD": "XAU_USD",
}

CSV_COLUMNS = [
    "time",
    "instrument",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "complete",
]


def parse_date(value: str) -> datetime:
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(value, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    raise argparse.ArgumentTypeError(
        f"Invalid date '{value}'. Use YYYY-MM-DD or 'YYYY-MM-DD HH:MM:SS'."
    )


def resolve_instrument(value: str) -> str:
    normalized = value.upper().replace("/", "_").replace("-", "_")
    return INSTRUMENT_ALIASES.get(normalized, normalized)


def format_oanda_time(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def oanda_get(
    base_url: str,
    token: str,
    path: str,
    params: dict[str, Any],
) -> dict[str, Any]:
    response = requests.get(
        f"{base_url}{path}",
        headers={"Authorization": f"Bearer {token}"},
        params=params,
        timeout=30,
    )
    if response.status_code == 401:
        raise RuntimeError("OANDA rejected the API token. Check OANDA_API_TOKEN.")
    if response.status_code == 404:
        raise RuntimeError("OANDA instrument not found. Check the instrument name.")
    response.raise_for_status()
    return response.json()


def candle_to_row(instrument: str, candle: dict[str, Any]) -> dict[str, str]:
    mid = candle["mid"]
    return {
        "time": candle["time"],
        "instrument": instrument,
        "open": mid["o"],
        "high": mid["h"],
        "low": mid["l"],
        "close": mid["c"],
        "volume": str(candle.get("volume", "")),
        "complete": str(candle.get("complete", "")),
    }


def fetch_oanda_candles(
    base_url: str,
    token: str,
    instrument: str,
    timeframe_name: str,
    start: datetime,
    end: datetime,
    sleep_seconds: float,
) -> list[dict[str, str]]:
    rows_by_time: dict[str, dict[str, str]] = {}
    cursor = start
    step = TIMEFRAME_DELTAS[timeframe_name]
    granularity = TIMEFRAMES[timeframe_name]

    while cursor < end:
        payload = oanda_get(
            base_url,
            token,
            f"/v3/instruments/{instrument}/candles",
            {
                "from": format_oanda_time(cursor),
                "to": format_oanda_time(end),
                "granularity": granularity,
                "price": "M",
                "count": 5000,
            },
        )
        candles = payload.get("candles", [])
        if not candles:
            break

        for candle in candles:
            rows_by_time[candle["time"]] = candle_to_row(instrument, candle)

        last_time = datetime.fromisoformat(candles[-1]["time"].replace("Z", "+00:00"))
        next_cursor = last_time + step
        if next_cursor <= cursor:
            break
        cursor = next_cursor

        if sleep_seconds > 0:
            time.sleep(sleep_seconds)

    return [rows_by_time[key] for key in sorted(rows_by_time)]


def export_csv(rows: list[dict[str, str]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def export_history(
    instruments: list[str],
    timeframe_name: str,
    start: datetime,
    end: datetime,
    output_dir: Path,
    environment: str,
    token: str,
    sleep_seconds: float,
) -> None:
    base_url = OANDA_URLS[environment]

    for requested in instruments:
        instrument = resolve_instrument(requested)
        rows = fetch_oanda_candles(
            base_url=base_url,
            token=token,
            instrument=instrument,
            timeframe_name=timeframe_name,
            start=start,
            end=end,
            sleep_seconds=sleep_seconds,
        )
        if not rows:
            print(f"Skipped {requested} -> {instrument} because OANDA returned no candles.")
            continue

        safe_instrument = instrument.replace("/", "_")
        output_path = output_dir / f"oanda_{safe_instrument}_{timeframe_name}_{start.date()}_{end.date()}.csv"
        export_csv(rows, output_path)
        print(f"Saved {len(rows):,} candles: {requested} -> {instrument} -> {output_path}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export TradFi spot XAU/USD candle history from OANDA to CSV."
    )
    parser.add_argument(
        "--symbols",
        nargs="+",
        default=["XAUUSD.s"],
        help="Symbols or aliases. XAUUSD.s, XAUUSD, XAU, GOLD all map to OANDA XAU_USD.",
    )
    parser.add_argument(
        "--timeframe",
        default="H1",
        choices=sorted(TIMEFRAMES),
        help="Candle timeframe.",
    )
    parser.add_argument("--start", required=True, type=parse_date, help="UTC start date.")
    parser.add_argument("--end", required=True, type=parse_date, help="UTC end date.")
    parser.add_argument("--output-dir", default="data", type=Path, help="Folder for CSV files.")
    parser.add_argument(
        "--environment",
        choices=sorted(OANDA_URLS),
        default=os.getenv("OANDA_ENVIRONMENT", "practice"),
        help="OANDA environment.",
    )
    parser.add_argument(
        "--token",
        default=os.getenv("OANDA_API_TOKEN"),
        help="OANDA API token. You can also set OANDA_API_TOKEN.",
    )
    parser.add_argument(
        "--sleep",
        type=float,
        default=0.1,
        help="Seconds to sleep between paginated OANDA requests.",
    )
    args = parser.parse_args()

    if args.end <= args.start:
        raise SystemExit("--end must be later than --start")
    if not args.token:
        raise SystemExit(
            "Missing OANDA API token. Set OANDA_API_TOKEN or pass --token.\n"
            "Example: export OANDA_API_TOKEN='your_token_here'"
        )

    export_history(
        instruments=args.symbols,
        timeframe_name=args.timeframe,
        start=args.start,
        end=args.end,
        output_dir=args.output_dir,
        environment=args.environment,
        token=args.token,
        sleep_seconds=args.sleep,
    )


if __name__ == "__main__":
    main()
