import sqlite3
from pathlib import Path
import pandas as pd
from .futures_store import DB

def ingest(folder=Path('data/live/futures/test'), db=DB):
    folder=Path(folder)
    d=pd.read_csv(folder/'definition_multiday.csv')
    s=pd.read_csv(folder/'daily_statistics.csv',dtype={'quantity':'Int64'})
    s['quantity']=s.quantity.mask(s.quantity==9223372036854775807)
    d['contract_multiplier']=d.contract_multiplier.mask(d.contract_multiplier==2147483647)
    with sqlite3.connect(db,timeout=30) as c:
        c.execute('BEGIN IMMEDIATE')
        # Stage tables and swap within one transaction; source CSVs are full snapshots.
        for name,frame in [('contract_definitions',d),('statistics_events',s)]:
            c.execute(f'CREATE TABLE IF NOT EXISTS {name} (payload TEXT)')
            # pandas sqlite to_sql commits independently; use explicit inserts instead.
            c.execute(f'DROP TABLE {name}')
            cols=list(frame.columns)
            types=['INTEGER' if pd.api.types.is_integer_dtype(frame[k]) else 'REAL' if pd.api.types.is_float_dtype(frame[k]) else 'TEXT' for k in cols]
            c.execute(f'CREATE TABLE {name} ('+','.join(f'"{k}" {t}' for k,t in zip(cols,types))+')')
            c.executemany(f'INSERT INTO {name} VALUES ('+','.join('?' for _ in cols)+')', (tuple(None if pd.isna(v) else (v.item() if hasattr(v,"item") else v) for v in row) for row in frame.itertuples(index=False,name=None)))
        c.execute('CREATE INDEX IF NOT EXISTS stats_lookup ON statistics_events(symbol,publisher_id,instrument_id,ts_ref,stat_type)')
    return len(d),len(s)

if __name__=='__main__':
    print('Imported definitions, statistics:',ingest())
