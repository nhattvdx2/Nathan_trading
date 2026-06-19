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

## Run Automatically On A VPS Every 4 Hours

The included systemd timer updates all current CSV timeframes, commits changes,
and pushes them to Git at `00:05`, `04:05`, `08:05`, `12:05`, `16:05`, and
`20:05` UTC. A small randomized delay prevents every installed instance from
connecting at exactly the same second.

On an Ubuntu/Debian VPS, clone the repository using SSH and configure a GitHub
deploy key (with write access) or another non-interactive Git credential. Then:

```bash
sudo apt-get update
sudo apt-get install -y git python3 util-linux
git clone git@github.com:nhattvdx2/get_data_trading.git
cd get_data_trading
chmod +x scripts/update_and_push.sh deploy/install-systemd.sh
git config user.name "Trading Data Bot"
git config user.email "trading-bot@localhost"
./deploy/install-systemd.sh
```

If you are logged in as root, create a dedicated service user and install for
that user instead of running the data job as root:

```bash
useradd --system --create-home --shell /bin/bash tradingbot
chown -R tradingbot:tradingbot /opt/apps/get_data_trading
SERVICE_USER=tradingbot ./deploy/install-systemd.sh
```

Test the complete update and push flow immediately:

```bash
sudo systemctl start get-data-trading.service
journalctl -u get-data-trading.service -n 100 --no-pager
```

Check the next scheduled runs:

```bash
systemctl list-timers get-data-trading.timer
```

Optional settings can be placed in `/etc/get-data-trading.env`:

```bash
TIMEFRAMES="D 4H 1H 15M 5M 1M"
GIT_REMOTE=origin
GIT_BRANCH=main
PYTHON_BIN=python3
```

After changing that file, no daemon reload is needed. The new values are read on
the next run. The runner uses `flock`, so a slow update cannot overlap the next
scheduled one. If the VPS was offline at a scheduled time, `Persistent=true`
runs one catch-up job after it boots.
