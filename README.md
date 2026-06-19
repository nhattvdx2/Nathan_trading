# Get Data Trading

Incrementally update OANDA XAUUSD candle history in CSV files. The price feed is
`OANDA:XAUUSD`, read from TradingView's public chart stream, so no OANDA token or
third-party Python package is required.

The link:

```text
https://vn.tradingview.com/chart/?symbol=OANDA%3AXAUUSD
```

maps to TradingView symbol:

```text
OANDA:XAUUSD
```

## Install

No third-party Python package is required for the TradingView exporter.

```bash
python3 -m venv venv
source venv/bin/activate
python3 -m pip install -r requirements.txt
```

## Update One Timeframe

```bash
python3 market_history_export.py --timeframe 1H
```

## Update Multiple Timeframes

```bash
python3 market_history_export.py --timeframes D 4H 1H 15M
```

Output files are saved to `data/` with stable names:

- `OANDA_XAUUSD_D.csv`
- `OANDA_XAUUSD_4H.csv`
- `OANDA_XAUUSD_1H.csv`
- `OANDA_XAUUSD_15M.csv`

Legacy timeframe names such as `D1`, `H4`, `H1`, and `M15` are also accepted.

## Timeframes

Preferred values:

- `1M`, `3M`, `5M`, `15M`, `30M`
- `1H`, `2H`, `4H`
- `D`, `W`, `MN`

## Update Behavior

- All timestamps are stored in UTC.
- If a file exists, the script starts one candle before its latest timestamp.
- Existing and downloaded candles are merged by timestamp and sorted ascending.
- Only closed candles are stored.
- The completed CSV is written to a temporary file and atomically replaces the
  destination file.
- Existing files are validated before an update. Invalid columns, timestamps,
  duplicates, or ordering stop the update with a clear error.
- A missing or empty file is initialized using a timeframe-specific history
  window. The provider may return less data than requested.

The optional `--bars` argument overrides the number of chart bars requested per
batch:

```bash
python3 market_history_export.py --timeframe 15M --bars 5000
```

## CSV Columns

`timestamp`, `symbol`, `open`, `high`, `low`, `close`, `volume`, `source`.

## Note

TradingView does not provide a public official REST API for historical candles. This script connects to the same chart data stream used by the TradingView web chart for public symbols. For critical production use, a broker/data-vendor API is usually safer.
