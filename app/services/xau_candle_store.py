"""Persistent Bybit TradFi XAUUSD.s history shared by account reports.

Only unfinished bars may change between snapshots. Closed-bar conflicts
abort the entire update. A database lease prevents duplicate worker polls.
"""
from app.db.connection import transaction
from app.providers.bybit_xau import HOUR, INTERVALS, aggregate_h4


def aggregate(candles, duration):
    groups = {}
    for candle in candles:
        start = candle['time'] // duration * duration
        groups.setdefault(start, []).append(candle)
    return [dict(time=start, open=group[0]['open'], high=max(c['high'] for c in group),
                 low=min(c['low'] for c in group), close=group[-1]['close'],
                 observed_at=max(c['observed_at'] for c in group), count=len(group))
            for start, group in sorted(groups.items())]


def overlay(coarse, fine, duration, count, now_ms):
    result = {c['time']: c for c in coarse}
    for c in aggregate(fine, duration):
        # Never replace a full historical bar with a partial fine-data edge.
        if c['count'] == count or c['time'] not in result or c['time'] + duration > now_ms:
            result[c['time']] = c
    return sorted(result.values(), key=lambda c: c['time'])


def frames(rows, now_ms):
    by_interval = {i: [] for i in INTERVALS}
    for row in rows:
        by_interval[row['interval']].append(dict(row))
    m15 = overlay(by_interval['15'], by_interval['5'], HOUR // 4, 3, now_ms)
    h1 = overlay(by_interval['60'], m15, HOUR, 4, now_ms)
    h4 = aggregate_h4(h1, now_ms)
    observations = {}
    for bar in h1:
        start = bar['time'] // (4*HOUR) * (4*HOUR)
        observations[start] = max(observations.get(start, 0), bar['observed_at'])
    for c in h4:
        c['observed_at'] = observations[c['time']]
    result = {'H4': h4, 'H1': h1, 'M15': m15}
    for tf, duration in [('H4', 4*HOUR), ('H1', HOUR), ('M15', HOUR//4)]:
        for c in result[tf]:
            c['closed'] = c['time'] + duration <= c['observed_at']
    return result


def sufficient(data):
    return all(sum(c['closed'] for c in data[tf]) >= 250 for tf in ('H4', 'H1', 'M15'))


def read_rows(conn):
    return conn.execute('SELECT * FROM xau_candles ORDER BY time').fetchall()


def merge(conn, interval, candles, now_ms):
    for c in candles:
        old = conn.execute('SELECT * FROM xau_candles WHERE interval=? AND time=?', (interval, c['time'])).fetchone()
        if old and old['time'] + INTERVALS[interval] <= old['observed_at']:
            if any(old[k] != c[k] for k in ('open', 'high', 'low', 'close')):
                raise ValueError('Conflicting closed candle history')
        conn.execute('INSERT INTO xau_candles VALUES (?, ?, ?, ?, ?, ?, ?) '
                     'ON CONFLICT(interval, time) DO UPDATE SET open=excluded.open, high=excluded.high, '
                     'low=excluded.low, close=excluded.close, observed_at=excluded.observed_at',
                     (interval, c['time'], c['open'], c['high'], c['low'], c['close'], now_ms))


def sync_and_read(conn, provider, now):
    now_ms = int(now.timestamp()*1000)
    with transaction(conn):
        acquired = conn.execute('UPDATE xau_sync SET lease_until=? WHERE id=1 AND lease_until<=? '
                                'AND (updated_at=0 OR updated_at<=?)',
                                (now_ms+30*60*1000, now_ms, now_ms-4*HOUR)).rowcount
    if acquired:
        try:
            existing = read_rows(conn)
            pending = []
            staged = {(r['interval'], r['time']): dict(r) for r in existing}
            ready = sufficient(frames(existing, now_ms))
            for interval in INTERVALS:
                prior = [r for r in existing if r['interval'] == interval]
                since = max(r['time'] for r in prior) if prior and ready else None
                # M5 is the incremental source; coarse data is only bootstrap fallback.
                if interval != '5' and ready:
                    break
                page = provider.history(now, interval, since)
                if not page and interval == '5' and ready:
                    raise ValueError('Bybit returned no incremental M5 candles')
                pending.append((interval, page))
                for c in page:
                    staged[interval, c['time']] = dict(c, interval=interval, observed_at=now_ms)
                ready = sufficient(frames(sorted(staged.values(), key=lambda c: c['time']), now_ms))
                if ready:
                    break
            with transaction(conn):
                for source, candles in pending:
                    merge(conn, source, candles, now_ms)
                if ready:
                    conn.execute('UPDATE xau_sync SET updated_at=? WHERE id=1', (now_ms,))
        finally:
            conn.execute('UPDATE xau_sync SET lease_until=0 WHERE id=1')
    data = frames(read_rows(conn), now_ms)
    if not sufficient(data):
        raise ValueError('Insufficient Bybit history: need 250 closed bars per frame')
    data['stale'] = any(now_ms - max(min(c['time']+duration, c['observed_at']) for c in data[tf]) > age
                        for tf, duration, age in [('H1', HOUR, 90*60*1000), ('M15', HOUR//4, 30*60*1000)])
    return data
