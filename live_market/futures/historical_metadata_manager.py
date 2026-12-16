"""Append historical metadata; estimate by default, reserve before paid requests."""
import argparse, sqlite3, os, math, json
from datetime import date
from decimal import Decimal
from .futures_config import DATASET, CONTINUOUS_SYMBOLS

def batches(start,end):
    while start<end:
        nxt=min(end,date(start.year+(start.month==12),start.month%12+1,1))
        yield str(start),str(nxt)
        start=nxt

def append(c,table,frame):
    import pandas as pd
    frame=frame.reset_index() if 'ts_recv' not in frame.columns else frame
    cols=[r[1] for r in c.execute(f'PRAGMA table_info({table})')]
    if not {'ts_recv','ts_event','publisher_id','instrument_id'}.issubset(frame.columns):
        raise ValueError('Missing metadata identity columns')
    if not set(cols).issubset(frame.columns):
        raise ValueError(f'Schema mismatch: {set(cols)-set(frame.columns)}')
    def value(v,k):
        if pd.isna(v): return None
        if k in ('ts_recv','ts_event','ts_ref','expiration','activation'):
            return str(pd.Timestamp(v))
        if k=='quantity' and v==9223372036854775807: return None
        if k=='contract_multiplier' and v==2147483647: return None
        return v.item() if hasattr(v,'item') else v
    names=','.join('"'+k+'"' for k in cols)
    marks=','.join('?' for _ in cols)
    # Full row equality preserves distinct revisions; NULL-safe comparison.
    where=' AND '.join('"'+k+'" IS ?' for k in cols)
    c.execute(f'CREATE INDEX IF NOT EXISTS {table}_meta_identity ON {table}(publisher_id,instrument_id,ts_recv)')
    sql=f'INSERT INTO {table} ({names}) SELECT {marks} WHERE NOT EXISTS (SELECT 1 FROM {table} WHERE {where})'
    before=c.total_changes
    for row in frame[cols].itertuples(index=False,name=None):
        vals=tuple(value(v,k) for v,k in zip(row,cols))
        c.execute(sql,vals+vals)
    return c.total_changes-before

def main():
    p=argparse.ArgumentParser(); p.add_argument('--start',type=date.fromisoformat,default=date(2025,11,1)); p.add_argument('--end',type=date.fromisoformat,default=date(2026,12,5)); p.add_argument('--max-cost',type=Decimal,default=Decimal('1')); p.add_argument('--db',default='data/live/futures/futures.db'); p.add_argument('--execute',action='store_true'); a=p.parse_args()
    if a.start>=a.end or not a.max_cost.is_finite() or not 0<a.max_cost<=1: p.error('Invalid dates or budget (maximum $1)')
    import databento as db
    from dotenv import load_dotenv
    load_dotenv(); client=db.Historical(key=os.environ['DATABENTO_API_KEY'])
    c=sqlite3.connect(a.db,timeout=60)
    c.execute('CREATE TABLE IF NOT EXISTS metadata_download_batches (job TEXT PRIMARY KEY, cost_units INTEGER NOT NULL,status TEXT NOT NULL, rows INTEGER)'); c.commit()
    budget=int(a.max_cost*1000000); plan=[]
    for schema,table in [('definition','contract_definitions'),('statistics','statistics_events')]:
        for start,end in batches(a.start,a.end):
            params=dict(dataset=DATASET,symbols=CONTINUOUS_SYMBOLS,stype_in='continuous',schema=schema,start=start,end=end)
            job=json.dumps(params,sort_keys=True)
            old=c.execute('SELECT status FROM metadata_download_batches WHERE job=?',(job,)).fetchone()
            if old:
                if old[0]!='complete': raise RuntimeError('Unresolved reserved request; reconcile billing before retry')
                print('SKIP',schema,start,end); continue
            cost=float(client.metadata.get_cost(**params))
            if not math.isfinite(cost) or cost<0: raise RuntimeError('Invalid estimate')
            units=math.ceil(cost*1000000); plan.append((job,params,table,units)); print(schema,start,end,f'${units/1e6:.6f}',flush=True)
    reserved=c.execute('SELECT COALESCE(SUM(cost_units),0) FROM metadata_download_batches').fetchone()[0]
    projected=reserved+sum(x[3] for x in plan); print(f'Projected cumulative ${projected/1e6:.6f}; limit ${budget/1e6:.6f}')
    if projected>budget: raise RuntimeError('Budget exceeded')
    if not a.execute: print('Estimate only; no data requests'); return
    for job,params,table,units in plan:
        c.execute('BEGIN IMMEDIATE')
        reserved=c.execute('SELECT COALESCE(SUM(cost_units),0) FROM metadata_download_batches').fetchone()[0]
        if reserved+units>budget: c.rollback(); raise RuntimeError('Budget exceeded')
        c.execute('INSERT INTO metadata_download_batches VALUES (?,?,?,NULL)',(job,units,'reserved')); c.commit()
        frame=client.timeseries.get_range(**params).to_df()
        with c:
            inserted=append(c,table,frame) if len(frame) else 0
            c.execute('UPDATE metadata_download_batches SET status=?,rows=? WHERE job=?',('complete',len(frame),job))
        print(params['schema'],params['start'],'received',len(frame),'inserted',inserted,flush=True)
    c.close()
if __name__=='__main__': main()
