from datetime import datetime, timezone
import json
import pytest

from app.providers.bybit_xau import parse_candles, aggregate_h4, HOUR
from app.providers.ai import AiProvider
from app.services.xau_evidence import ema, decision


def test_xau_fixed_routine_and_source(market_auth, fake_providers):
    response = market_auth.post('/api/v1/market/ai-analysis/refresh')
    assert response.status_code == 202, response.text
    report = response.json()['xau']
    assert report['symbol'] == 'XAUUSD.s'
    assert report['source'] == 'Bybit TradFi'
    assert [s['number'] for s in report['routine']] == list(range(2, 10))
    assert [s['title'] for s in report['routine']] == ['H4/H1', 'POI', 'Scenario', 'Wait', 'Trigger', 'CheckList', 'Trade', 'Manage']
    assert report['action'] == 'wait'
    assert [f['timeframe'] for f in report['frames']] == ['H4', 'H1', 'M15']
    assert all(s['role'] != 'completed' for s in report['routine'])
    cached = market_auth.get('/api/v1/market/ai-analysis').json()
    assert cached['id'] == response.json()['id']
    assert fake_providers.xau.calls == 1


def test_no_strategy_never_calls_providers(auth, fake_providers):
    response = auth.post('/api/v1/market/ai-analysis/refresh')
    assert response.status_code == 202
    assert response.json()['xau']['dataStatus'] == 'strategy_missing'
    assert fake_providers.ai.calls == fake_providers.xau.calls == 0


def test_ai_text_attaches_to_numbered_steps(market_auth):
    report = market_auth.post('/api/v1/market/ai-analysis/refresh').json()['xau']
    assert [s['number'] for s in report['routine'] if '\n\n' in s['detail']] == [2, 3, 4]


def test_duplicate_required_note_blocks_analysis(market_auth, fake_providers):
    market_auth.post('/api/v1/strategy-notes', json={'title': 'Current Leg', 'content': 'Duplicate', 'kind': 'strategy'})
    result = market_auth.post('/api/v1/market/ai-analysis/refresh').json()['xau']
    assert result['dataStatus'] == 'strategy_missing'
    assert fake_providers.xau.calls == 0


@pytest.mark.parametrize('failure', ['stale', 'should_fail'])
def test_missing_or_stale_candles_never_call_ai(market_auth, fake_providers, failure):
    setattr(fake_providers.xau, failure, True)
    response = market_auth.post('/api/v1/market/ai-analysis/refresh')
    assert response.status_code == 202
    report = response.json()['xau']
    assert report['dataStatus'] == ('stale' if failure == 'stale' else 'unavailable')
    assert report['bias'] == 'no_trade'
    assert report['poiLow'] is None
    assert fake_providers.ai.calls == 0


def test_changed_strategy_invalidates_cached_analysis(market_auth):
    market_auth.post('/api/v1/market/ai-analysis/refresh')
    note = market_auth.get('/api/v1/strategy-notes?kind=strategy').json()['items'][0]
    market_auth.patch('/api/v1/strategy-notes/'+note['id'], json={'content': note['content']+'\nChanged rule'})
    assert market_auth.get('/api/v1/market/ai-analysis').status_code == 204


def test_reordered_routine_rejected(market_auth, fake_providers):
    notes = market_auth.get('/api/v1/strategy-notes?kind=strategy').json()['items']
    note = next(n for n in notes if n['title'] == 'Ichigyo zammai')
    market_auth.patch('/api/v1/strategy-notes/'+note['id'], json={'content': note['content'].replace('5. Wait', '5. Trade')})
    result = market_auth.post('/api/v1/market/ai-analysis/refresh').json()
    assert result['xau']['dataStatus'] == 'strategy_missing'
    assert fake_providers.ai.calls == 0


def test_stale_cache_read_does_not_expose_old_bias(market_auth, db_path):
    from app.db.connection import connect
    market_auth.post('/api/v1/market/ai-analysis/refresh')
    conn = connect(db_path)
    row = conn.execute('SELECT payload_json FROM ai_analyses').fetchone()
    payload = json.loads(row['payload_json'])
    payload['xau']['frames'][1]['as_of'] = '2020-01-01T00:00:00+00:00'
    conn.execute('UPDATE ai_analyses SET payload_json=?', (json.dumps(payload),))
    conn.close()
    result = market_auth.get('/api/v1/market/ai-analysis').json()
    assert result['xau']['dataStatus'] == 'stale'
    assert result['xau']['bias'] == 'no_trade'
    assert result['xau']['poiLow'] is None


def test_candles_reject_invalid_numbers_and_include_open_bar():
    start = 1_700_000_000_000 // HOUR * HOUR
    row = [str(start), '100', '103', '99', '102']
    payload = {'ret_code': 0, 'result': {'list': [row]}}
    assert len(parse_candles(payload, start+HOUR-1)) == 1
    assert len(parse_candles(payload, start+HOUR)) == 1
    payload['result']['list'][0][2] = 'NaN'
    with pytest.raises(ValueError):
        parse_candles(payload, start+HOUR)


def test_aggregate_includes_open_time_bucket():
    start = 1_700_000_000_000 // (4*HOUR) * (4*HOUR)
    bars = [dict(time=start+i*HOUR, open=100+i, high=102+i, low=99+i, close=101+i) for i in range(10)]
    result = aggregate_h4(bars, start+10*HOUR)
    assert result == [dict(time=start+4*HOUR, open=104, high=109, low=103, close=108),
                      dict(time=start+8*HOUR, open=108, high=111, low=107, close=110)]


def test_ema_uses_sma_seed():
    assert ema([1, 2, 3, 4], 3) == 3


def test_ema_cannot_override_bearish_structure_or_transition():
    h4 = dict(structure='bearish', momentum='bullish', ema_alignment='bullish', current_leg='transition', swings=[], candles=[])
    h1 = dict(structure='bullish', current_leg='bullish_impulse')
    assert decision([h4, h1])['bias'] == 'no_trade'
    h4['current_leg'] = 'bullish_correction'
    assert decision([h4, h1])['bias'] != 'buy'


def test_model_cannot_add_steps_or_override_bias(monkeypatch):
    provider = AiProvider(api_key='test', api_url='unused', model='test')
    monkeypatch.setattr(provider, '_chat', lambda *args: dict(summary='x', observation='x', poi='x', scenario='x', bias='buy', steps=[]))
    with pytest.raises(ValueError):
        provider.analyse_market(account_id='a', locale='vi', context={})


def test_unconfigured_ai_keeps_rules_report(market_auth, fake_providers, monkeypatch):
    monkeypatch.setattr(type(fake_providers.ai), 'configured', property(lambda self: False))
    result = market_auth.post('/api/v1/market/ai-analysis/refresh').json()
    assert result['xau']['dataStatus'] == 'ready'
    assert result['xau']['commentaryStatus'] == 'rules_only'
    assert result['model'] == 'zen1-rules'
    assert fake_providers.ai.calls == 0


def test_bybit_history_must_advance():
    from app.providers.bybit_xau import BybitXauProvider
    now = datetime.now(timezone.utc)
    start = int(now.timestamp()*1000)//HOUR*HOUR - 500*HOUR
    payload = {'ret_code': 0, 'result': {'list': [[str(start+i*HOUR), '100', '102', '99', '101'] for i in range(500)]}}
    provider = BybitXauProvider()
    provider._fetch_page = lambda end, interval: payload
    assert len(provider.history(now, '60')) == 500
    with pytest.raises(ValueError, match='gap'):
        provider.history(now, '60', start-HOUR)


def test_m15_ai_commentary_and_closed_time(market_auth):
    from datetime import timedelta
    response = market_auth.post('/api/v1/market/ai-analysis/refresh')
    assert response.status_code == 202, response.text
    report = response.json()['xau']
    frame = report['frames'][2]
    assert frame['timeframe'] == 'M15'
    assert 'M15' in frame['commentary']
    last_open = datetime.fromtimestamp(frame['candles'][-1]['time']/1000, timezone.utc)
    assert datetime.fromisoformat(frame['asOf']) == last_open + timedelta(minutes=15)
    assert report['version'] == 'zen1-xau-v3'
    assert len(report['routine']) == 8
    assert market_auth.get('/api/v1/market/ai-analysis').json()['xau']['frames'][2]['commentary'] == frame['commentary']


def test_only_m15_stale_invalidates_cached_commentary(market_auth, db_path):
    from datetime import timedelta
    from app.db.connection import connect
    market_auth.post('/api/v1/market/ai-analysis/refresh')
    conn = connect(db_path)
    payload = json.loads(conn.execute('SELECT payload_json FROM ai_analyses').fetchone()['payload_json'])
    payload['xau']['frames'][2]['as_of'] = (datetime.now(timezone.utc)-timedelta(minutes=31)).isoformat()
    conn.execute('UPDATE ai_analyses SET payload_json=?', (json.dumps(payload),))
    conn.close()
    result = market_auth.get('/api/v1/market/ai-analysis').json()['xau']
    assert result['dataStatus'] == 'stale'
    assert result['bias'] == 'no_trade'
    assert result['frames'][2]['commentary'] == ''


def test_m15_parser_uses_15_minute_boundaries():
    start = 1_700_000_000_000 // HOUR * HOUR + HOUR//4
    payload = {'ret_code': 0, 'result': {'list': [[str(start), '100', '103', '99', '102']]}}
    assert len(parse_candles(payload, start+HOUR//4-1, HOUR//4)) == 1
    assert len(parse_candles(payload, start+HOUR//4, HOUR//4)) == 1
    with pytest.raises(ValueError):
        parse_candles(payload, start+HOUR)


def test_m15_cannot_override_h4_h1_bias(market_auth, fake_providers):
    first = market_auth.post('/api/v1/market/ai-analysis/refresh').json()['xau']
    market_auth.app.state.limiter.reset()
    original = fake_providers.xau.fetch
    def fetch(now):
        result = original(now)
        for c in result['M15']:
            c.update(open=4000, high=4000, low=4000, close=4000)
        return result
    fake_providers.xau.fetch = fetch
    second = market_auth.post('/api/v1/market/ai-analysis/refresh').json()['xau']
    assert second['frames'][2]['structure'] == 'range'
    assert (second['bias'], second['score']) == (first['bias'], first['score'])


def test_missing_m15_blocks_ai(market_auth, fake_providers):
    original = fake_providers.xau.fetch
    def fetch(now):
        result = original(now)
        result['M15'] = result['M15'][-10:]
        return result
    fake_providers.xau.fetch = fetch
    result = market_auth.post('/api/v1/market/ai-analysis/refresh').json()['xau']
    assert result['dataStatus'] == 'unavailable'
    assert fake_providers.ai.calls == 0
