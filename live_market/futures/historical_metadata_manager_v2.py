"""Estimate by default; explicit paid execution, durable reservations and cache."""
import argparse, json, math, os, hashlib, csv
from pathlib import Path
from datetime import date
from decimal import Decimal
from .historical_metadata_manager import batches
from .futures_config import DATASET, CONTINUOUS_SYMBOLS
from database.connection_pool import get_pool, close_pool
from psycopg import sql

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / 'data/live/futures/metadata_cache_v2'
TABLES = {'definition':'contract_definitions','statistics':'statistics_events'}

def columns(c, table):
    return c.execute('SELECT column_name,data_type FROM information_schema.columns WHERE table_schema=%s AND table_name=%s ORDER BY ordinal_position', ('futures',table)).fetchall()

def save_cache(frame, path, cols):
    import pandas as pd
    if 'ts_recv' not in frame.columns: frame=frame.reset_index()
    if len(frame) and not set(k for k,t in cols).issubset(frame.columns): raise RuntimeError('Missing source columns')
    tmp=path.with_suffix('.tmp')
    with tmp.open('w',encoding='utf-8') as f:
        for row in frame.reindex(columns=[k for k,t in cols]).itertuples(index=False,name=None):
            vals=[]
            for v,(k,t) in zip(row,cols):
                if pd.isna(v) or (k=='quantity' and v==9223372036854775807) or (k=='contract_multiplier' and v==2147483647): v=None
                elif k in ('ts_recv','ts_event','ts_ref','expiration','activation'): v=str(pd.Timestamp(v))
                elif hasattr(v,'item'): v=v.item()
                if v is not None and t=='text': v=str(v)
                vals.append(v)
            f.write(json.dumps(vals,allow_nan=False)+'\n')
        f.flush(); os.fsync(f.fileno())
    os.replace(tmp,path)

def ingest(c, table, cols, path):
    target=sql.Identifier('futures',table); names=sql.SQL(',').join(sql.Identifier(k) for k,t in cols)
    c.execute(sql.SQL('LOCK TABLE {} IN SHARE ROW EXCLUSIVE MODE').format(target))
    c.execute(sql.SQL('CREATE TEMP TABLE te_stage (LIKE {}) ON COMMIT DROP').format(target))
    count=0
    with c.cursor() as cur:
        with cur.copy(sql.SQL('COPY te_stage ({}) FROM STDIN').format(names)) as cp:
            with path.open(encoding='utf-8') as f:
                for line in f: cp.write_row(json.loads(line)); count+=1
    # Deduplicate full rows, preserving differing revisions. Indexed identity narrows comparisons.
    identity=sql.SQL(' AND ').join(sql.SQL('d.{} = s.{}').format(sql.Identifier(k),sql.Identifier(k)) for k in ('publisher_id','instrument_id','ts_recv'))
    equal=sql.SQL(' AND ').join(sql.SQL('d.{} IS NOT DISTINCT FROM s.{}').format(sql.Identifier(k),sql.Identifier(k)) for k,t in cols)
    inserted=c.execute(sql.SQL('INSERT INTO {} ({}) SELECT {} FROM (SELECT DISTINCT {} FROM te_stage) s WHERE NOT EXISTS (SELECT 1 FROM {} d WHERE {} AND {})').format(target,names,names,names,target,identity,equal)).rowcount
    return count,inserted

def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--execute',action='store_true'); p.add_argument('--retry-reserved',action='store_true',help='Authorize a second paid request for unresolved reservation'); p.add_argument('--max-cost',type=Decimal,default=Decimal('1')); a=p.parse_args()
    if not a.max_cost.is_finite() or not 0<a.max_cost<=1: p.error('Budget must be >0 and <=1 USD')
    if a.retry_reserved and not a.execute: p.error('Retry requires --execute')
    from dotenv import load_dotenv
    import databento as db
    load_dotenv(ROOT/'.env'); client=db.Historical(key=os.environ['DATABENTO_API_KEY'])
    budget=int(a.max_cost*1000000)
    with get_pool().connection() as c:
        if not c.execute('SELECT pg_try_advisory_lock(107620)').fetchone()[0]: raise RuntimeError('Another V2 process is active')
        try:
            ledger={r[0]:(r[1],r[2]) for r in c.execute('SELECT job,cost_units,status FROM futures.metadata_download_batches')}
            reserved=sum(v[0] for v in ledger.values()); plan=[]
            for schema,table in TABLES.items():
                for start,end in batches(date(2025,11,1),date(2026,12,5)):
                    params=dict(dataset=DATASET,symbols=CONTINUOUS_SYMBOLS,stype_in='continuous',schema=schema,start=start,end=end)
                    job=json.dumps(params,sort_keys=True); old=ledger.get(job); path=CACHE/(hashlib.sha256(job.encode()).hexdigest()+'.jsonl')
                    if old and old[1]=='complete': print('SKIP',schema,start); continue
                    if old and old[1]!='reserved': raise RuntimeError('Unknown checkpoint status')
                    cached=bool(old and path.exists())
                    if path.exists() and not old: raise RuntimeError('Cache without reservation; reconcile manually')
                    cost=0 if cached else float(client.metadata.get_cost(**params))
                    if not math.isfinite(cost) or cost<0: raise RuntimeError('Invalid cost')
                    units=math.ceil(cost*1000000); plan.append((job,params,table,path,old,cached,units)); print(schema,start, 'reserved' if old else 'new', f'additional estimate ${units/1e6:.6f}')
            projected=reserved+sum(x[-1] for x in plan); print(f'Existing reservations ${reserved/1e6:.6f}; projected ${projected/1e6:.6f}; cap ${budget/1e6:.6f}')
            if projected>budget: raise RuntimeError('Budget exceeded')
            if not a.execute: print('Estimate only; no data requests or writes'); return
            if any(old and not cached for _,_,_,_,old,cached,_ in plan) and not a.retry_reserved: raise RuntimeError('Unresolved reservation; reconcile billing and explicitly authorize retry')
            CACHE.mkdir(parents=True,exist_ok=True); c.commit()
            for job,params,table,path,old,cached,units in plan:
                cols=columns(c,table)
                if not cols: raise RuntimeError('Missing destination table')
                if not cached:
                    c.execute('LOCK TABLE futures.metadata_download_batches IN SHARE ROW EXCLUSIVE MODE')
                    total=c.execute('SELECT COALESCE(SUM(cost_units),0) FROM futures.metadata_download_batches').fetchone()[0]
                    if total+units>budget: raise RuntimeError('Budget exceeded')
                    c.execute("INSERT INTO futures.metadata_download_batches(job,cost_units,status,rows) VALUES (%s,%s,'reserved',NULL) ON CONFLICT(job) DO UPDATE SET cost_units=futures.metadata_download_batches.cost_units+EXCLUDED.cost_units WHERE futures.metadata_download_batches.status='reserved'",(job,units)); c.commit()
                    frame=client.timeseries.get_range(**params).to_df(); save_cache(frame,path,cols)
                count,inserted=ingest(c,table,cols,path)
                c.execute("UPDATE futures.metadata_download_batches SET status='complete',rows=%s WHERE job=%s AND status='reserved'",(count,job)); c.commit()
                print(params['schema'],params['start'],'received',count,'inserted',inserted,flush=True)
        finally:
            c.rollback(); c.execute('SELECT pg_advisory_unlock(107620)'); c.commit()

if __name__=='__main__':
    try: main()
    finally: close_pool()
