from datetime import datetime, timedelta, timezone

import pytest

from app.db.connection import connect
from app.db.migrate import migrate
from app.providers.bybit_xau import BybitXauProvider, HOUR, INTERVALS, parse_candles
from app.services.xau_evidence import frame_evidence


@pytest.fixture
def candle_feed(tmp_path):
    path = str(tmp_path / 'candles.sqlite3')
    conn = connect(path)
    migrate(conn)
    conn.close()
    provider = BybitXauProvider(db_path=path)
    calls = []

    def history(now, interval, since=None):
        calls.append((interval, since))
        duration = INTERVALS[interval]
        latest = int(now.timestamp()*1000) // duration * duration
        count = {'5': 300, '15': 400, '60': 1201}[interval]
        return [dict(time=latest-i*duration, open=100., high=102., low=99., close=101.)
                for i in reversed(range(count))]

    provider.history = history
    return provider, calls


NOW = datetime(2026, 9, 9, 12, 2, tzinfo=timezone.utc)


def test_bootstrap_fallback_persists_and_four_hour_increment(candle_feed):
    provider, calls = candle_feed
    first = provider.fetch(NOW)
    assert [i for i, _ in calls] == ['5', '15', '60']
    assert all(sum(c['closed'] for c in first[tf]) >= 250 for tf in ('M15', 'H1', 'H4'))
    assert not first['stale']
    provider.sync_due(NOW+timedelta(hours=3))
    assert len(calls) == 3
    assert all(not first[tf][-1]['closed'] for tf in ('M15', 'H1', 'H4'))
    assert frame_evidence(first['M15'], 'M15')['as_of'] == NOW.isoformat()
    # A restarted provider reads the same persistent cache without network access.
    restarted = BybitXauProvider(db_path=provider.db_path)
    restarted.history = lambda *args: pytest.fail('Cache should not fetch')
    assert not restarted.fetch(NOW+timedelta(minutes=30))['stale']
    assert restarted.fetch(NOW+timedelta(minutes=31))['stale']
    second = provider.fetch(NOW+timedelta(hours=4))
    assert [i for i, _ in calls] == ['5', '15', '60', '5']
    assert calls[-1][1] is not None
    assert second['H4'][0]['time'] == first['H4'][0]['time']
    assert len(second['H4']) > len(first['H4'])
    assert not second['stale']


def test_closed_conflict_rolls_back_and_releases_lease(candle_feed):
    provider, _ = candle_feed
    provider.fetch(NOW)
    original = provider.history

    def conflicting(*args):
        page = original(*args)
        page[0]['close'] = 100.5
        return page

    provider.history = conflicting
    conn = connect(provider.db_path)
    before = [tuple(r) for r in conn.execute('SELECT * FROM xau_candles ORDER BY interval,time')]
    with pytest.raises(ValueError, match='Conflicting closed'):
        provider.fetch(NOW+timedelta(hours=4))
    assert [tuple(r) for r in conn.execute('SELECT * FROM xau_candles ORDER BY interval,time')] == before
    assert conn.execute('SELECT lease_until FROM xau_sync').fetchone()[0] == 0
    conn.close()


def test_open_candle_can_update_but_does_not_count_as_closed(candle_feed):
    provider, _ = candle_feed
    first = provider.fetch(NOW)
    with pytest.raises(ValueError, match='250 closed'):
        frame_evidence(first['M15'][-250:], 'M15')
    original = provider.history
    stamp = first['M15'][-1]['time']

    def updated(*args):
        page = original(*args)
        next(c for c in page if c['time'] == stamp)['close'] = 100.5
        return page

    provider.history = updated
    provider.fetch(NOW+timedelta(hours=4))
    conn = connect(provider.db_path)
    assert conn.execute("SELECT close FROM xau_candles WHERE interval='5' AND time=?", (stamp,)).fetchone()[0] == 100.5
    conn.close()


@pytest.mark.parametrize('prices', [ ['0','103','99','102'], ['100','99','98','102'],
                                    ['100','inf','99','102'], ['100','103','101','102'] ])
def test_invalid_ohlc(prices):
    stamp = int(NOW.timestamp()*1000)//HOUR*HOUR
    with pytest.raises(ValueError):
        parse_candles({'ret_code': 0, 'result': {'list': [[stamp, *prices]]}}, stamp)


def test_future_and_conflicting_open_duplicates():
    stamp = int(NOW.timestamp()*1000)//HOUR*HOUR
    row = [stamp, 100, 103, 99, 102]
    with pytest.raises(ValueError, match='Future'):
        parse_candles({'ret_code': 0, 'result': {'list': [row]}}, stamp-1)
    with pytest.raises(ValueError, match='Conflicting duplicate'):
        parse_candles({'ret_code': 0, 'result': {'list': [row, [stamp, 100, 103, 99, 101]]}}, stamp)


def test_other_worker_lease_prevents_network(candle_feed):
    provider, calls = candle_feed
    provider.fetch(NOW)
    conn = connect(provider.db_path)
    conn.execute('UPDATE xau_sync SET lease_until=?', (int((NOW+timedelta(hours=5)).timestamp()*1000),))
    assert provider.fetch(NOW+timedelta(hours=4))['stale']
    assert len(calls) == 3
    conn.close()
