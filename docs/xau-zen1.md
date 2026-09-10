# XAUUSD.s · Zen-1 market analysis (v3)

Analysis requires exactly one current-account strategy note with each title: Ichigyo zammai, H4/H1, Current Leg. Other accounts are never queried. The Ichigyo routine has eight steps numbered 2–9: H4/H1, POI, Scenario, Wait, Trigger, CheckList, Trade, Manage. Missing, duplicate or reordered required notes block analysis. Unrelated notes are allowed. Note changes invalidate cached reports.

## Persisted candles

Only Bybit TradFi XAUUSD.s is used. The public web endpoint is https://api2.bybit.com/fapi/copymt5/kline with interval=5, 15 or 60, limit=500 and millisecond to. This is a web endpoint, not a documented V5 stability contract.

Migration 0020 adds xau_candles and xau_sync. Bootstrap prioritizes M5, then uses M15 and H1 to supplement limited history until H4, H1 and M15 each have at least 250 closed candles. Bootstrap reads up to eight pages per interval and stops at retention boundaries. Subsequent fetches overlap the latest stored M5 bar and append new candles. Historical rows are retained. A database lease prevents concurrent workers from duplicating requests; failed updates do not advance the successful-sync timestamp.

The lifespan worker checks once a minute and fetches when four hours have elapsed since the last successful update. Restarts preserve that schedule. Analysis refresh uses the same due check. XAU_POLL_ENABLED=false disables background polling for offline tests; the default is true. Candle updates do not regenerate AI commentary.

Fine candles aggregate to M15, H1 and UTC H4 buckets at 00/04/08/12/16/20. Complete fine coverage takes precedence over fallback coarse candles; partial fine history does not overwrite a full coarse candle. The first H4 bucket is excluded because history may start mid-bucket. Session breaks can shorten bars. No synthetic candles fill closures.

OHLC must be finite and positive with low ≤ open/close ≤ high. Timestamps must be integral, aligned and not in the future. Conflicting duplicates within a response or pagination are rejected. Across snapshots, only previously unfinished candles may change. Closed-candle conflicts roll back the update.

Open candles contribute provisional indicators and carry closed=false in the response. They do not count toward the minimum 250 closed bars and cannot confirm pivots. Closure uses the last observation, so cached unfinished bars do not automatically become confirmed closes as time passes. asOf is the earlier of observation and candle close.

## Freshness and AI

H1 older than 90 minutes or M15 older than 30 minutes makes the entire report stale/no_trade and clears actionable POI, scenario and commentary. Cached GET responses enforce the same thresholds. Exactly 90/30 minutes is allowed. Four-hour polling intentionally leaves stale periods between updates; report refresh does not bypass this schedule.

EMA20/50/200 use SMA initialization and recursive smoothing. Structure outranks EMA. Pivots require two closed bars on each side. Momentum compares five-bar change against 0.5 ATR14. H1 and M15 location uses the H4 swing midpoint; POI uses H4 pivot wick-to-body. These are disclosed implementation conventions, not validated performance claims. M15 never overrides H4/H1 bias or confirms an M5 trigger.

The AI explains steps 2–4 and M15 using five validated text fields. It cannot overwrite structured bias, prices or routine order. Checklist/Trade remain conditional and action remains wait. No orders are placed. AI_API_URL, AI_MODEL, AI_API_KEY and XAU_AI_TIMEOUT configure commentary; without a key, deterministic evidence remains available. zen1-xau-v3 invalidates older cached reports.

## Validation

Run the backend pytest suite and frontend production build. Live source/storage smoke: PYTHONPATH=. .venv/bin/python scripts/check_xau_persistence.py. This writes an isolated temporary database and prints only candle counts and status.
