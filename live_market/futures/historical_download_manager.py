"""Monthly OHLCV ingestion with durable estimated-cost reservations."""
import argparse
import math
import os
from contextlib import closing
from decimal import Decimal, ROUND_CEILING
import pandas as pd
from dotenv import load_dotenv
from .futures_config import DATASET, SCHEMA, CONTINUOUS_SYMBOLS
from .futures_store import connect


def units(value):
    d = Decimal(str(value))
    if not d.is_finite() or d < 0:
        raise ValueError('Invalid estimated cost')
    return int((d * 1000000).to_integral_value(rounding=ROUND_CEILING))


def batches(start, end):
    while start < end:
        stop = min(end, start + pd.offsets.MonthBegin(1))
        yield start, stop
        start = stop


def validated_rows(df, start, end):
    if df.empty:
        raise ValueError('Empty response')
    missing = set(CONTINUOUS_SYMBOLS) - set(df.symbol)
    if missing:
        raise ValueError(f'Missing aliases: {sorted(missing)}')
    seen = set()
    for ts, r in df.iterrows():
        ts = pd.Timestamp(ts).tz_convert('UTC')
        prices = tuple(float(r[k]) for k in ('open','high','low','close'))
        o,h,l,c = prices
        v = int(r.volume)
        if not start <= ts < end or ts != ts.floor('min') or not all(map(math.isfinite, prices)) or h < max(o,l,c) or l > min(o,h,c) or v < 0 or v != r.volume:
            raise ValueError(f'Invalid candle: {ts}')
        alias = str(r.symbol)
        if alias not in CONTINUOUS_SYMBOLS:
            raise ValueError(f'Unexpected alias {alias}')
        key = (alias, ts.isoformat())
        if key in seen:
            raise ValueError(f'Duplicate alias/timestamp: {key}')
        seen.add(key)
        yield (*key, int(r.publisher_id), int(r.instrument_id), *prices, v)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--start', required=True)
    p.add_argument('--end', required=True)
    p.add_argument('--max-cost', required=True)
    p.add_argument('--execute', action='store_true', help='Authorize paid requests')
    a = p.parse_args()
    start,end = (pd.to_datetime(x,utc=True) for x in (a.start,a.end))
    if pd.isna(start) or pd.isna(end) or start >= end: p.error('Invalid dates')
    budget = units(a.max_cost)
    load_dotenv()
    key = os.getenv('DATABENTO_API_KEY')
    if not key: raise RuntimeError('Missing DATABENTO_API_KEY')
    import databento as db
    client = db.Historical(key=key)
    job = '|'.join([DATASET,SCHEMA,','.join(CONTINUOUS_SYMBOLS),start.isoformat(),end.isoformat()])
    with closing(connect()) as c:
        c.execute('CREATE TABLE IF NOT EXISTS history_download_batches(job TEXT, start TEXT, end TEXT, cost_units INTEGER, status TEXT, rows INTEGER, PRIMARY KEY(job,start,end))')
        c.commit()
        existing = {(s,e):(cost,status) for s,e,cost,status in c.execute('SELECT start,end,cost_units,status FROM history_download_batches WHERE job=?',(job,))}
        spent = sum(cost for cost,status in existing.values())
        plan = []
        for s,e in batches(start,end):
            k=(s.isoformat(),e.isoformat())
            if k in existing:
                if existing[k][1] != 'complete':
                    raise RuntimeError(f'Uncertain paid batch {k}; inspect provider billing and checkpoint before retrying. No automatic retry.')
                print('SKIP completed', *k); continue
            params=dict(dataset=DATASET,schema=SCHEMA,symbols=CONTINUOUS_SYMBOLS,stype_in='continuous',start=k[0],end=k[1])
            cost=units(client.metadata.get_cost(**params))
            plan.append((s,e,k,params,cost))
            print(*k, f'${cost/1e6:.6f}',flush=True)
        total=spent+sum(x[-1] for x in plan)
        print(f'Reserved previously ${spent/1e6:.6f}; projected total ${total/1e6:.6f}; budget ${budget/1e6:.6f}')
        if total>budget: raise RuntimeError('Budget exceeded; no new downloads')
        if not a.execute:
            print('Estimate only. Use --execute to download.'); return
        for s,e,k,params,_ in plan:
            cost=units(client.metadata.get_cost(**params))
            with c:
                c.execute('BEGIN IMMEDIATE')
                if c.execute('SELECT 1 FROM history_download_batches WHERE job=? AND start=? AND end=?',(job,*k)).fetchone():
                    raise RuntimeError('Checkpoint changed; rerun manager')
                reserved=c.execute('SELECT COALESCE(SUM(cost_units),0) FROM history_download_batches WHERE job=?',(job,)).fetchone()[0]
                if reserved+cost>budget: raise RuntimeError('Updated estimate exceeds budget')
                c.execute('INSERT INTO history_download_batches VALUES (?,?,?,?,?,?)',(job,*k,cost,'reserved',0))
            # Reservation is committed BEFORE any potentially billable call.
            df=client.timeseries.get_range(**params).to_df()
            rows=list(validated_rows(df,s,e))
            with c:
                before=c.total_changes
                c.executemany('INSERT OR IGNORE INTO candles VALUES (?,?,?,?,?,?,?,?,?)',rows)
                inserted=c.total_changes-before
                c.execute('UPDATE history_download_batches SET status=?,rows=? WHERE job=? AND start=? AND end=?',('complete',len(rows),job,*k))
            print(f'COMPLETE {k[0]}: received {len(rows)}, inserted {inserted}',flush=True)
        print('Coverage (UTC dates, not exchange sessions):')
        for row in c.execute('SELECT alias,COUNT(*),MIN(ts),MAX(ts),COUNT(DISTINCT substr(ts,1,10)),COUNT(DISTINCT instrument_id) FROM candles GROUP BY alias'):
            print(row)
        print('Download completed. Contract definitions and rollover audit still required.')

if __name__=='__main__': main()
