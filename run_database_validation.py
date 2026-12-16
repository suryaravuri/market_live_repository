"""Read-only Trading Edge migration validation. Run with collectors stopped."""
import sqlite3, hashlib, struct, json, time, re
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
from itertools import zip_longest
ROOT=Path(__file__).resolve().parent
TABLES={'candles':5465227,'contract_definitions':5650,'statistics_events':323607,'history_download_batches':13,'metadata_download_batches':16}
TEXT_FIELDS={'settl_currency','secsubtype','underlying','strike_price_currency','leg_raw_symbol','leg_instrument_class'}
def q(s): return '"'+s.replace('"','""')+'"'
def encode(row):
    # Typed, length-delimited representation; preserve exact text and float bits.
    out=bytearray()
    for v in row:
        if v is None: tag,b=b'N',b''
        elif isinstance(v,int): tag,b=b'I',str(v).encode()
        elif isinstance(v,float): tag,b=b'F',struct.pack('>d',v)
        elif isinstance(v,str): tag,b=b'T',v.encode('utf-8')
        elif isinstance(v,bytes): tag,b=b'B',v
        else: raise TypeError(type(v).__name__)
        out.extend(tag+struct.pack('>Q',len(b))+b)
    return bytes(out)
def normalize(row,info,table):
    return tuple(float(v) if v is not None and f[2].upper()=='REAL' and not(table=='contract_definitions' and f[1] in TEXT_FIELDS) else v for v,f in zip(row,info))
def instant(s):
    # UTC nanosecond ordering, without floating-point conversion.
    m=re.fullmatch(r'(\d{4}-\d\d-\d\d)[ T](\d\d:\d\d:\d\d)(?:\.(\d{1,9}))?(Z|[+-]\d\d:\d\d)',s)
    if not m: raise ValueError('Unsupported timestamp: '+repr(s))
    d,t,f,z=m.groups(); dt=datetime.fromisoformat(d+'T'+t+('+00:00' if z=='Z' else z)).astimezone(timezone.utc)
    return dt.strftime('%Y-%m-%dT%H:%M:%S')+'.'+(f or '').ljust(9,'0')
def main(report):
    import psycopg
    from dotenv import dotenv_values
    cfg=dotenv_values(ROOT/'.env'); path=ROOT/'data/live/futures/futures.db'
    with sqlite3.connect(path.as_uri()+'?mode=ro',uri=True) as src, psycopg.connect(host=cfg['POSTGRES_HOST'],port=cfg['POSTGRES_PORT'],dbname=cfg['POSTGRES_DB'],user=cfg['POSTGRES_USER'],password=cfg['POSTGRES_PASSWORD'],connect_timeout=10) as dst:
        src.execute('PRAGMA query_only=ON'); src.execute('BEGIN')
        dst.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        if src.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]: raise RuntimeError('SQLite integrity failed')
        for table,expected in TABLES.items():
            start=time.monotonic(); info=src.execute(f'PRAGMA table_info({q(table)})').fetchall(); cols=[f[1] for f in info]; fields=','.join(map(q,cols)); target='futures.'+q(table)
            if not cols: raise RuntimeError('Missing source table '+table)
            a=src.execute(f'SELECT count(*) FROM {q(table)}').fetchone()[0]; b=dst.execute(f'SELECT count(*) FROM {target}').fetchone()[0]
            if a!=b or a!=expected: raise RuntimeError(f'{table}: count mismatch {a}/{b}, expected {expected}')
            if table=='candles':
                keys=[f[1] for f in sorted(info,key=lambda f:f[5]) if f[5]]
                if keys!=['alias','ts','publisher_id','instrument_id']: raise RuntimeError('Unexpected candle key')
                order=','.join(q(k)+(' COLLATE BINARY' if k in ('alias','ts') else '') for k in keys)
                pgorder=','.join(q(k)+(' COLLATE "C"' if k in ('alias','ts') else '') for k in keys)
                sc=src.execute(f'SELECT {fields} FROM {q(table)} ORDER BY {order}')
                with dst.cursor(name='validate_candles') as pc:
                    pc.itersize=10000; pc.execute(f'SELECT {fields} FROM {target} ORDER BY {pgorder}')
                    n=0
                    for x,y in zip_longest(sc,pc):
                        if x is None or y is None or encode(normalize(x,info,table))!=encode(y): raise RuntimeError(f'Candle value mismatch at ordered row {n+1}')
                        n+=1
                        if n%500000==0: print(f'candles compared: {n:,}/{a:,}',flush=True)
                    if n!=a: raise RuntimeError('Candle comparison count mismatch')
            else:
                # Unkeyed metadata: compare row hash multisets, including duplicate multiplicity.
                sc=src.execute(f'SELECT {fields} FROM {q(table)}')
                counts=Counter(hashlib.sha256(encode(normalize(r,info,table))).digest() for r in sc)
                with dst.cursor(name='validate_'+table) as pc:
                    pc.itersize=10000; pc.execute(f'SELECT {fields} FROM {target}')
                    for r in pc:
                        h=hashlib.sha256(encode(r)).digest()
                        if counts[h]<=0: raise RuntimeError(f'{table}: unexpected destination row')
                        counts[h]-=1
                        if counts[h]==0: del counts[h]
                if counts: raise RuntimeError(f'{table}: missing destination rows')
            report['tables'][table]={'rows':a,'value_match':True,'seconds':round(time.monotonic()-start,2)}
            print(f'PASS {table}: {a:,} rows, values matched',flush=True)
        coverage=dst.execute('SELECT alias,count(*),min(ts),max(ts) FROM futures.candles GROUP BY alias ORDER BY alias').fetchall()
        report['coverage']=coverage
        if len(coverage)!=16: raise RuntimeError('Expected 16 aliases')
        for r in coverage: print('Coverage:',*r,flush=True)
        first=dst.execute('SELECT alias,publisher_id,instrument_id,min(ts) FROM futures.candles GROUP BY 1,2,3').fetchall()
        defs={}
        for pub,i,recv,event in dst.execute('SELECT publisher_id,instrument_id,ts_recv,ts_event FROM futures.contract_definitions'):
            if recv is not None and event is not None:
                k=(pub,i); available=max(instant(recv),instant(event)); defs[k]=min(defs.get(k,available),available)
        missing=[(alias,pub,i,ts) for alias,pub,i,ts in first if (pub,i) not in defs or defs[pub,i]>instant(ts)]
        report['pit']={'groups':len(first),'missing':missing,'scope':'first candle per alias/publisher/instrument; both receive and event time <= candle'}
        print(f'PIT coverage: {len(first)-len(missing)}/{len(first)}',flush=True)
        if len(first)!=116 or missing: raise RuntimeError('PIT coverage differs from expected baseline')
        start=time.monotonic(); rows=dst.execute('SELECT ts,open,high,low,close,volume FROM futures.candles WHERE alias=%s ORDER BY ts DESC LIMIT 1000',(coverage[0][0],)).fetchall()
        report['benchmark']={'query':'latest 1000 candles for one alias','rows':len(rows),'seconds':round(time.monotonic()-start,4)}
        print('Benchmark:',report['benchmark'],flush=True)
if __name__=='__main__':
    report={'status':'FAIL','tables':{}}; code=1
    try:
        main(report); report['status']='PASS'; code=0
    except Exception as e:
        report['error']=str(e); print(f'STOP: {type(e).__name__}: {e}',flush=True)
    finally:
        folder=ROOT/'logs/pipelines'; folder.mkdir(parents=True,exist_ok=True)
        path=folder/('database-validation-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json')
        path.write_text(json.dumps(report,indent=2,default=str),encoding='utf-8'); print(f"{report['status']}: report {path}",flush=True)
    raise SystemExit(code)
