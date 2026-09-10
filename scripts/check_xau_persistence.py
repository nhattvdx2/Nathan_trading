"""Live Bybit smoke check, writing only an isolated temporary DB."""
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import tempfile

from app.db.connection import connect
from app.db.migrate import migrate
from app.providers.bybit_xau import BybitXauProvider


def main():
    directory = Path(tempfile.mkdtemp(prefix='xau-candle-smoke-'))
    path = str(directory / 'candles.sqlite3')
    conn = connect(path)
    migrate(conn)
    provider = BybitXauProvider(db_path=path)
    now = datetime.now(timezone.utc)
    data = provider.fetch(now)
    print(json.dumps({'db': path, 'stale': data['stale'],
                      'frames': {tf: {'total': len(data[tf]), 'closed': sum(c['closed'] for c in data[tf]),
                                      'latest_closed': data[tf][-1]['closed']}
                                 for tf in ('H4', 'H1', 'M15')},
                      'stored': [dict(r) for r in conn.execute('SELECT interval, count(*) AS count FROM xau_candles GROUP BY interval')]}, indent=2), flush=True)
    provider.history = lambda *args: (_ for _ in ()).throw(AssertionError('Unexpected second fetch'))
    assert provider.fetch(now)['H4'] == data['H4']
    assert provider.fetch(now+timedelta(hours=2))['stale']
    print('Persistence, cache reuse and stale checks passed.', flush=True)
    conn.close()


if __name__ == '__main__':
    main()
