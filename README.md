# Get Data Trading

Export chart candles for TradingView symbol `OANDA:XAUUSD` to CSV.

The link:

```text
https://vn.tradingview.com/chart/?symbol=OANDA%3AXAUUSD
```

maps to TradingView symbol:

```text
OANDA:XAUUSD
```

`XAUUSD.s` is accepted as a local alias and is mapped to `OANDA:XAUUSD`.

## Install

No third-party Python package is required for the TradingView exporter.

```bash
python3 -m venv venv
source venv/bin/activate
python3 -m pip install -r requirements.txt
```

## Export XAUUSD From TradingView

```bash
python3 market_history_export.py \
  --symbols OANDA:XAUUSD \
  --timeframe H1 \
  --start 2024-01-01 \
  --end 2024-12-31
```

You can also use your familiar alias:

```bash
python3 market_history_export.py \
  --symbols XAUUSD.s \
  --timeframe H1 \
  --start 2024-01-01 \
  --end 2024-12-31
```

Output CSV files are saved to `data/`.

## Timeframes

Supported values:

- `M1`, `M3`, `M5`, `M15`, `M30`
- `H1`, `H2`, `H4`
- `D1`, `W1`, `MN1`

## Bars Limit

TradingView returns recent bars from the chart stream. The script estimates how many bars are needed from your start date and filters the requested date range afterward.

If your date range is old and the output is empty, increase `--bars`:

```bash
python3 market_history_export.py \
  --symbols OANDA:XAUUSD \
  --timeframe H1 \
  --start 2024-01-01 \
  --end 2024-12-31 \
  --bars 30000
```

## CSV Columns

`time`, `symbol`, `open`, `high`, `low`, `close`, `volume`, `source`.

## Note

TradingView does not provide a public official REST API for historical candles. This script connects to the same chart data stream used by the TradingView web chart for public symbols. For critical production use, a broker/data-vendor API is usually safer.
