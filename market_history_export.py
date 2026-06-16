from __future__ import annotations

import argparse
import csv
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests


BASE_URL = "https://api.bybit.com"

TIMEFRAMES = {
    "M1": "1",
    "M3": "3",
    "M5": "5",
    "M15": "15",
    "M30": "30",
    "H1": "60",
    "H2": "120",
    "H4": "240",
    "H6": "360",
    "H12": "720",
    "D1": "D",
    "W1": "W",
    "MN1": "M",
}

DEFAULT_CATEGORIES = ["spot", "linear"]
DEFAULT_KEYWORDS = ["XAUT", "PAXG", "GOLD", "XAU"]

CSV_COLUMNS = [
    "time",
    "category",
    "symbol",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "turnover",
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


def to_ms(value: datetime) -> int:
    return int(value.timestamp() * 1000)


def bybit_get(path: str, params: dict[str, Any]) -> dict[str, Any]:
    response = requests.get(f"{BASE_URL}{path}", params=params, timeout=30)
    response.raise_for_status()
    payload = response.json()
    if payload.get("retCode") != 0:
        raise RuntimeError(f"Bybit API error {payload.get('retCode')}: {payload.get('retMsg')}")
    return payload["result"]


def instrument_matches(item: dict[str, Any], keywords: list[str]) -> bool:
    text = " ".join(
        str(item.get(field, ""))
        for field in ("symbol", "baseCoin", "quoteCoin", "displayName", "contractType")
    ).upper()
    return any(keyword.upper() in text for keyword in keywords)


def fetch_instruments(category: str, keywords: list[str]) -> list[dict[str, str]]:
    instruments: list[dict[str, str]] = []
    cursor = ""

    while True:
        params: dict[str, Any] = {"category": category, "limit": 1000}
        if cursor:
            params["cursor"] = cursor

        result = bybit_get("/v5/market/instruments-info", params)
        for item in result.get("list", []):
            if item.get("status") != "Trading":
                continue
            if not instrument_matches(item, keywords):
                continue
            instruments.append(
                {
                    "category": category,
                    "symbol": item["symbol"],
                    "baseCoin": item.get("baseCoin", ""),
                    "quoteCoin": item.get("quoteCoin", ""),
                }
            )

        cursor = result.get("nextPageCursor") or ""
        if not cursor:
            break

    return instruments


def discover_gold_instruments(categories: list[str], keywords: list[str]) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    seen = set()

    for category in categories:
        for item in fetch_instruments(category, keywords):
            key = (item["category"], item["symbol"])
            if key in seen:
                continue
            seen.add(key)
            found.append(item)

    return sorted(found, key=lambda item: (item["category"], item["symbol"]))


def normalize_user_symbols(symbols: list[str], categories: list[str]) -> list[dict[str, str]]:
    instruments = []
    for symbol in symbols:
        clean_symbol = symbol.upper().replace("/", "").replace("-", "")
        for category in categories:
            instruments.append(
                {
                    "category": category,
                    "symbol": clean_symbol,
                    "baseCoin": "",
                    "quoteCoin": "",
                }
            )
    return instruments


def fetch_klines(
    category: str,
    symbol: str,
    interval: str,
    start_ms: int,
    end_ms: int,
    sleep_seconds: float,
) -> list[dict[str, str]]:
    rows_by_time: dict[int, dict[str, str]] = {}
    page_end = end_ms

    while page_end > start_ms:
        result = bybit_get(
            "/v5/market/kline",
            {
                "category": category,
                "symbol": symbol,
                "interval": interval,
                "start": start_ms,
                "end": page_end,
                "limit": 1000,
            },
        )
        klines = result.get("list", [])
        if not klines:
            break

        oldest_time = page_end
        for item in klines:
            open_time = int(item[0])
            if open_time < start_ms or open_time > end_ms:
                continue
            oldest_time = min(oldest_time, open_time)
            rows_by_time[open_time] = {
                "time": datetime.fromtimestamp(open_time / 1000, tz=timezone.utc).isoformat(),
                "category": category,
                "symbol": symbol,
                "open": item[1],
                "high": item[2],
                "low": item[3],
                "close": item[4],
                "volume": item[5],
                "turnover": item[6],
            }

        next_page_end = oldest_time - 1
        if next_page_end >= page_end:
            break
        page_end = next_page_end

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
    instruments: list[dict[str, str]],
    timeframe_name: str,
    start: datetime,
    end: datetime,
    output_dir: Path,
    sleep_seconds: float,
) -> None:
    start_ms = to_ms(start)
    end_ms = to_ms(end)
    interval = TIMEFRAMES[timeframe_name]

    if not instruments:
        raise SystemExit(
            "No Bybit gold instruments found. Try passing symbols directly, for example: "
            "--symbols XAUTUSDT PAXGUSDT"
        )

    for instrument in instruments:
        category = instrument["category"]
        symbol = instrument["symbol"]
        try:
            rows = fetch_klines(category, symbol, interval, start_ms, end_ms, sleep_seconds)
        except (requests.RequestException, RuntimeError) as exc:
            print(f"Skipped {category}:{symbol} because Bybit returned an error: {exc}")
            continue

        if not rows:
            print(f"Skipped {category}:{symbol} because Bybit returned no candles.")
            continue

        output_path = output_dir / f"bybit_{category}_{symbol}_{timeframe_name}_{start.date()}_{end.date()}.csv"
        export_csv(rows, output_path)
        print(f"Saved {len(rows):,} candles: {category}:{symbol} -> {output_path}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export gold-related Bybit candle history to CSV."
    )
    parser.add_argument(
        "--symbols",
        nargs="+",
        help="Specific Bybit symbols. If omitted, the script discovers symbols by keywords.",
    )
    parser.add_argument(
        "--categories",
        nargs="+",
        default=DEFAULT_CATEGORIES,
        choices=["spot", "linear", "inverse"],
        help="Bybit market categories to query.",
    )
    parser.add_argument(
        "--keywords",
        nargs="+",
        default=DEFAULT_KEYWORDS,
        help="Keywords used to discover gold-related instruments.",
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
        "--sleep",
        type=float,
        default=0.1,
        help="Seconds to sleep between paginated Bybit requests.",
    )
    args = parser.parse_args()

    if args.end <= args.start:
        raise SystemExit("--end must be later than --start")

    if args.symbols:
        instruments = normalize_user_symbols(args.symbols, args.categories)
    else:
        instruments = discover_gold_instruments(args.categories, args.keywords)
        print("Discovered instruments:")
        for item in instruments:
            print(f"- {item['category']}:{item['symbol']}")

    export_history(
        instruments=instruments,
        timeframe_name=args.timeframe,
        start=args.start,
        end=args.end,
        output_dir=args.output_dir,
        sleep_seconds=args.sleep,
    )


if __name__ == "__main__":
    main()
