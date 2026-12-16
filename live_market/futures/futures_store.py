import sqlite3
from pathlib import Path
import pandas as pd
ROOT = Path('data/live/futures')
DB = ROOT / 'futures.db'
def connect():
    ROOT.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB, timeout=30)
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('CREATE TABLE IF NOT EXISTS candles(alias TEXT, ts TEXT, publisher_id INTEGER, instrument_id INTEGER, open REAL, high REAL, low REAL, close REAL, volume INTEGER, PRIMARY KEY(alias,ts,publisher_id,instrument_id))')
    return conn

def save(df):
    if df.empty: return 0
    rows=[]
    for ts,r in df.iterrows():
        values=[float(r[k]) for k in ('open','high','low','close')]
        import math
        if not all(math.isfinite(x) for x in values) or values[1]<max(values[0],values[2],values[3]) or values[2]>min(values[0],values[3]) or int(r.volume)<0: raise ValueError('Invalid OHLCV row')
        rows.append((str(r.symbol),pd.Timestamp(ts).tz_convert('UTC').isoformat(),int(r.publisher_id),int(r.instrument_id),*values,int(r.volume)))
    with connect() as c:
        c.executemany('INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?,?,?)',rows)
    return len(rows)

def load(alias):
    with connect() as c:
        return pd.read_sql_query('SELECT * FROM candles WHERE alias=? ORDER BY ts',(c),params=(alias,))
