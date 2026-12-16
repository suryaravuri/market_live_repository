import json, sqlite3, os
from datetime import datetime, timedelta, timezone
from pathlib import Path
ROOT=Path('data/live/options')
def save(payload):
    ROOT.mkdir(parents=True,exist_ok=True)
    text=json.dumps(payload,allow_nan=False)
    path=ROOT/f"{payload['symbol']}_latest.json"
    with sqlite3.connect(ROOT/'options.db',timeout=30) as con:
        con.execute('PRAGMA journal_mode=WAL')
        con.execute('CREATE TABLE IF NOT EXISTS snapshots(symbol TEXT, timestamp TEXT, payload TEXT, PRIMARY KEY(symbol,timestamp))')
        previous=con.execute('SELECT payload FROM snapshots WHERE symbol=? ORDER BY timestamp DESC LIMIT 1',(payload['symbol'],)).fetchone()
        def comparable(p): return {k:v for k,v in p.items() if k not in ('generated_at','spot_age_seconds')}
        if not previous or comparable(json.loads(previous[0]))!=comparable(payload):
            con.execute('INSERT OR REPLACE INTO snapshots VALUES(?,?,?)',(payload['symbol'],payload['generated_at'],text))
        days=int(os.getenv('OPTIONS_RETENTION_DAYS','7'))
        if days>0:
            cutoff=(datetime.now(timezone.utc)-timedelta(days=days)).isoformat()
            con.execute('DELETE FROM snapshots WHERE timestamp<?',(cutoff,))
    tmp=path.with_suffix('.tmp'); tmp.write_text(text,encoding='utf-8'); tmp.replace(path)
