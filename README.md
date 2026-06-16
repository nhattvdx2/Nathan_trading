# Get Data Trading

Export candle history for gold-related trading pairs on Bybit to CSV.

This version uses Bybit public market data APIs, so it runs on Linux, macOS, or Windows and does not require MT5.

## Install

```bash
python3 -m venv venv
source venv/bin/activate
python3 -m pip install -r requirements.txt
```

## Discover Gold Pairs And Export

By default, the script searches Bybit `spot` and `linear` instruments with these keywords:

- `XAUT`
- `PAXG`
- `GOLD`
- `XAU`

Run:

```bash
python3 market_history_export.py \
  --timeframe H1 \
  --start 2024-01-01 \
  --end 2024-12-31
```

Output CSV files are saved to `data/`.

## Export Specific Symbols

If you know the exact Bybit symbols:

```bash
python3 market_history_export.py \
  --symbols XAUTUSDT PAXGUSDT \
  --categories spot linear \
  --timeframe H1 \
  --start 2024-01-01 \
  --end 2024-12-31
```

## Timeframes

Supported values:

- `M1`, `M3`, `M5`, `M15`, `M30`
- `H1`, `H2`, `H4`, `H6`, `H12`
- `D1`, `W1`, `MN1`

## Notes

- Bybit returns crypto/tokenized gold instruments, not MT5 broker CFD symbols like `XAUUSD`.
- Public API access does not require an API key for this script.
- CSV columns: `time`, `category`, `symbol`, `open`, `high`, `low`, `close`, `volume`, `turnover`.
