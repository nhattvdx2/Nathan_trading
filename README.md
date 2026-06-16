# Get Data Trading

Export TradFi spot XAU/USD candle history to CSV.

Important: `XAUUSD.s` is usually a broker-specific MT5 symbol suffix. Public APIs normally do not expose that exact suffix. This source maps `XAUUSD.s`, `XAUUSD`, `XAU`, and `GOLD` to OANDA's spot CFD instrument `XAU_USD`, not a futures contract and not a Bybit tokenized gold pair.

## Install

```bash
python3 -m venv venv
source venv/bin/activate
python3 -m pip install -r requirements.txt
```

## Configure OANDA

Create an OANDA API token, then set it on the VPS:

```bash
export OANDA_API_TOKEN="your_oanda_token_here"
export OANDA_ENVIRONMENT="practice"
```

Use `practice` for demo accounts and `live` for live accounts.

## Export XAUUSD.s

```bash
python3 market_history_export.py \
  --symbols XAUUSD.s \
  --timeframe H1 \
  --start 2024-01-01 \
  --end 2024-12-31
```

Output CSV files are saved to `data/`.

## Supported Aliases

These inputs all map to OANDA `XAU_USD`:

- `XAUUSD.s`
- `XAUUSD`
- `XAU`
- `GOLD`
- `XAU_USD`

## Timeframes

Supported values:

- `M1`, `M2`, `M4`, `M5`, `M10`, `M15`, `M30`
- `H1`, `H2`, `H3`, `H4`, `H6`, `H8`, `H12`
- `D1`, `W1`, `MN1`

## CSV Columns

`time`, `instrument`, `open`, `high`, `low`, `close`, `volume`, `complete`.

## Exact Broker Data

If you need the exact chart for a broker symbol named `XAUUSD.s`, you must use that broker's own API or MT5 terminal data. OANDA `XAU_USD` is a TradFi spot CFD replacement source, but it will not be byte-for-byte identical to another broker's `XAUUSD.s` chart.
