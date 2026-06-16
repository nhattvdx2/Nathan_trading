# Get Data Trading

Export candle history for Gold/XAU, Nasdaq 100, and S&P 500 to CSV on macOS, Linux, or Windows.

This version does not require MetaTrader 5. It uses Yahoo Finance through `yfinance`, so the data source is different from broker MT5 candles.

## Install

```bash
python3 -m pip install -r requirements.txt
```

On Windows, use:

```powershell
py -m pip install -r requirements.txt
```

## Run

Spot/index tickers:

```bash
python3 market_history_export.py --symbols XAU NAS100 SP500 --timeframe D1 --start 2024-01-01 --end 2024-12-31
```

Futures tickers:

```bash
python3 market_history_export.py --symbols XAU NAS100 SP500 --futures --timeframe D1 --start 2024-01-01 --end 2024-12-31
```

Output CSV files are saved to `data/`.

## Default symbol mapping

Spot/index mode:

- `XAU` -> `GC=F`
- `NAS100` -> `^NDX`
- `SP500` -> `^GSPC`

Futures mode:

- `XAU` -> `GC=F`
- `NAS100` -> `NQ=F`
- `SP500` -> `ES=F`

You can also pass Yahoo Finance tickers directly:

```bash
python3 market_history_export.py --symbols GC=F NQ=F ES=F --timeframe D1 --start 2020-01-01 --end 2024-12-31
```

## Timeframes

Supported values: `M1`, `M2`, `M5`, `M15`, `M30`, `H1`, `D1`, `W1`, `MN1`.

Yahoo Finance limits how far back intraday data can be downloaded. If you need many years of minute/hour candles, use `D1` or a paid market data API.

Typical Yahoo Finance intraday limits:

- `M1`: about the last 7 days
- `M2`, `M5`, `M15`, `M30`: about the last 60 days
- `H1`: about the last 730 days

For old ranges such as 2024 data, use `D1`.
