"""Bybit TradFi XAUUSD.s M5 history with M15/H1 bootstrap fallback."""
import json
import math
import threading
from datetime import datetime
from urllib.parse import urlencode
from urllib.request import Request, urlopen

SYMBOL = 'XAUUSD.s'
CHART_URL = 'https://www.bybit.com/vi-VN/trade/tradfi/XAUUSD.s'
KLINE_URL = 'https://api2.bybit.com/fapi/copymt5/kline'
HOUR = 3_600_000
INTERVALS = {'5': HOUR // 12, '15': HOUR // 4, '60': HOUR}


def parse_candles(payload: dict, now_ms: int, duration_ms: int = HOUR) -> list[dict]:
    if payload.get('ret_code') != 0:
        raise ValueError('Bybit rejected candle request')
    rows = payload.get('result', {}).get('list')
    if not isinstance(rows, list) or not rows:
        raise ValueError('Bybit returned no candles')
    candles = {}
    for row in rows:
        if not isinstance(row, list) or len(row) < 5:
            raise ValueError('Invalid candle shape')
        stamp = int(row[0])
        if float(row[0]) != stamp:
            raise ValueError('Invalid candle timestamp')
        prices = [float(v) for v in row[1:5]]
        o, h, l, c = prices
        if stamp <= 0 or stamp % duration_ms or not all(math.isfinite(p) and p > 0 for p in prices) or not l <= min(o, c) <= max(o, c) <= h:
            raise ValueError('Invalid candle OHLC or timestamp')
        if stamp > now_ms:
            raise ValueError('Future candle')
        candle = dict(time=stamp, open=o, high=h, low=l, close=c)
        if stamp in candles and candles[stamp] != candle:
            raise ValueError('Conflicting duplicate candles')
        candles[stamp] = candle
    return sorted(candles.values(), key=lambda c: c['time'])


def aggregate_h4(candles: list[dict], now_ms: int) -> list[dict]:
    groups = {}
    for c in candles:
        start = c['time'] // (4*HOUR) * (4*HOUR)
        groups.setdefault(start, []).append(c)
    bars = []
    first_bucket = min(groups) if groups else None
    for start, group in sorted(groups.items()):
        # Drop the leading bucket because pagination may start mid-bar.
        if start == first_bucket:
            continue
        bars.append(dict(time=start, open=group[0]['open'], high=max(c['high'] for c in group),
                         low=min(c['low'] for c in group), close=group[-1]['close']))
    return bars


class BybitXauProvider:
    def __init__(self, timeout: float = 15.0, db_path: str = ':memory:'):
        self.timeout = timeout
        self.db_path = db_path
        self._lock = threading.Lock()

    def _fetch_page(self, end: int, interval: str = '60') -> dict:
        query = urlencode(dict(symbol=SYMBOL, interval=interval, limit=500, to=end))
        request = Request(KLINE_URL + '?' + query, headers={'Accept': 'application/json', 'User-Agent': 'MeridianJournal/1.0'})
        with urlopen(request, timeout=self.timeout) as response:
            return json.loads(response.read(2_000_000))

    def fetch(self, now: datetime) -> dict:
        from app.db.connection import connect
        from app.services.xau_candle_store import sync_and_read
        with self._lock:
            conn = connect(self.db_path)
            try:
                return sync_and_read(conn, self, now)
            finally:
                conn.close()

    def sync_due(self, now: datetime) -> None:
        from app.db.connection import connect
        now_ms = int(now.timestamp()*1000)
        conn = connect(self.db_path)
        try:
            row = conn.execute('SELECT updated_at, lease_until FROM xau_sync WHERE id=1').fetchone()
            due = row['lease_until'] <= now_ms and (not row['updated_at'] or row['updated_at'] <= now_ms-4*HOUR)
        finally:
            conn.close()
        if due:
            self.fetch(now)

    def history(self, now: datetime, interval: str, since: int | None = None) -> list[dict]:
        now_ms = int(now.timestamp()*1000)
        end = now_ms
        candles = {}
        for _ in range(8):
            payload = self._fetch_page(end, interval)
            if payload.get('ret_code') == 0 and payload.get('result', {}).get('list') == []:
                break
            page = parse_candles(payload, now_ms, INTERVALS[interval])
            if not page or page[0]['time'] >= end:
                if page and all(candles.get(c['time']) == c for c in page):
                    break  # Retention boundary or ignored older cursor.
                raise ValueError('Bybit history did not advance')
            for c in page:
                if c['time'] in candles and candles[c['time']] != c:
                    raise ValueError('Conflicting history')
                candles[c['time']] = c
            next_end = page[0]['time'] - 1
            if next_end >= end:
                raise ValueError('Bybit pagination ignored')
            end = next_end
            if since is not None and page[0]['time'] <= since:
                break
            if len(page) < 500:
                break
        if since is not None and candles and min(candles) > since:
            raise ValueError('Bybit incremental history has a gap')
        return sorted(candles.values(), key=lambda c: c['time'])
